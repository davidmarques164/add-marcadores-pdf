"""
Aplicativo (Tkinter) para adicionar marcadores (bookmarks) a QUALQUER PDF.

O usuário:
    1. Escolhe o arquivo PDF de entrada.
    2. Escolhe a pasta de saída (o arquivo gerado terá o MESMO NOME do
       arquivo de entrada).
    3. Monta a árvore de marcadores:
       - manualmente, digitando título/página/frase de busca (ou marcando
         "abrir no topo da página"); OU
       - clicando em "Visualizar PDF e marcar texto" — a pré-visualização
         abre DENTRO da mesma janela, acima da árvore de marcadores, e você
         arrasta um retângulo sobre o texto que quer usar como marcador.
       Dentro da árvore dá pra:
       - clicar no título de um marcador pra renomeá-lo direto ali;
       - arrastar um item pra reordenar (solta perto do topo/base de outro
         item pra virar irmão dele) ou pra mudar de nível (arraste bem pra
         DIREITA pra virar filho do item onde soltar, ou bem pra ESQUERDA
         pra subir um nível).
    4. Clica em "Gerar PDF com marcadores".

Cada marcador é ancorado:
    - na posição Y exata da seleção (quando vem da pré-visualização); ou
    - na posição Y exata onde a "frase de busca" é encontrada no texto da
      página (quando digitada manualmente); ou
    - no topo da página (quando a opção "abrir no topo da página" é
      marcada, ou a frase de busca é deixada em branco).

Dependências:
    pip install pypdf pdfplumber PyMuPDF Pillow --break-system-packages
    (tkinter já vem com o Python na maioria das instalações;
     no Linux pode ser necessário: sudo apt install python3-tk)

Como usar:
    python3 marcadores_pdf_app.py
"""

import json
import os
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from pypdf import PdfReader, PdfWriter
from pypdf.generic import Fit
import pdfplumber
import fitz  # PyMuPDF
from PIL import Image, ImageTk


# ========================= LÓGICA (independente da interface) =========================

def norm(s: str) -> str:
    """Normaliza uma string para comparação (minúsculas, só alfanumérico)."""
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def localizar_coordenadas(caminho_pdf, itens_flat):
    """
    itens_flat: lista de tuplas (id_unico, pagina, frase_busca)
    Retorna dict: id_unico -> {"top": float|None, "height": float}
    Se frase_busca for vazia, "top" fica None (marcador abre no topo da página).
    """
    resultados = {}
    if not itens_flat:
        return resultados

    with pdfplumber.open(caminho_pdf) as pdf:
        total_paginas = len(pdf.pages)

        por_pagina = {}
        for item_id, pagina, frase in itens_flat:
            if pagina < 1 or pagina > total_paginas:
                raise ValueError(
                    f"Página {pagina} fora do intervalo do PDF (1 a {total_paginas})."
                )
            por_pagina.setdefault(pagina, []).append((item_id, frase))

        for pagina, subitens in por_pagina.items():
            page = pdf.pages[pagina - 1]
            words = page.extract_words()
            filtrado = [(norm(w["text"]), w["top"]) for w in words if norm(w["text"])]
            tokens = [t for t, _ in filtrado]

            for item_id, frase in subitens:
                if not (frase or "").strip():
                    resultados[item_id] = {"top": None, "height": page.height}
                    continue

                alvo = [norm(t) for t in frase.split() if norm(t)]
                n = len(alvo)
                top_encontrado = None

                for i in range(len(filtrado) - n + 1):
                    if tokens[i:i + n] == alvo:
                        top_encontrado = filtrado[i][1]
                        break

                if top_encontrado is None and n >= 2:
                    for i in range(len(filtrado) - 1):
                        if tokens[i:i + 2] == alvo[:2]:
                            top_encontrado = filtrado[i][1]
                            break

                resultados[item_id] = {"top": top_encontrado, "height": page.height}
    return resultados


def flatten(itens):
    """Achata a árvore (lista de dicts com 'filhos') numa lista simples."""
    flat = []
    for it in itens:
        flat.append(it)
        flat.extend(flatten(it["filhos"]))
    return flat


def montar_coords(caminho_pdf, itens_flat):
    """
    Monta o dict de coordenadas: usa a posição exata já conhecida
    (quando o item veio da pré-visualização) e só faz busca por texto
    pros itens que não têm posição exata guardada.
    """
    a_buscar = [
        (it["id"], it["pagina"], it["frase"])
        for it in itens_flat
        if it.get("top_exato") is None
    ]
    coords = localizar_coordenadas(caminho_pdf, a_buscar) if a_buscar else {}

    for it in itens_flat:
        if it.get("top_exato") is not None:
            coords[it["id"]] = {"top": it["top_exato"], "height": it["altura_pagina"]}

    return coords


def montar_outline(writer, itens, parent_outline, coords, margem):
    for it in itens:
        info = coords[it["id"]]
        if info["top"] is not None:
            top_pdf = info["height"] - info["top"] + margem
            fit = Fit.xyz(left=0, top=top_pdf, zoom=0)
        else:
            fit = Fit.xyz(left=0, top=info["height"], zoom=0)

        item = writer.add_outline_item(
            it["titulo"], it["pagina"] - 1, parent=parent_outline, fit=fit
        )
        montar_outline(writer, it["filhos"], item, coords, margem)


def gerar_pdf_com_marcadores(entrada, saida, estrutura, margem, log=print):
    log("Localizando coordenadas dos títulos no PDF...")
    flat_itens = flatten(estrutura)
    if not flat_itens:
        raise ValueError("A lista de marcadores está vazia.")

    coords = montar_coords(entrada, flat_itens)

    for it in flat_itens:
        if it["frase"] and it.get("top_exato") is None and coords[it["id"]]["top"] is None:
            log(f"[AVISO] Não encontrei '{it['frase']}' na página {it['pagina']}. "
                f"Esse marcador vai abrir no topo da página.")

    log("Gerando PDF com marcadores...")
    reader = PdfReader(entrada)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    montar_outline(writer, estrutura, None, coords, margem)

    if reader.metadata:
        writer.add_metadata(reader.metadata)

    os.makedirs(os.path.dirname(saida) or ".", exist_ok=True)
    with open(saida, "wb") as f:
        writer.write(f)
    log(f"OK! Gerado: {saida}")


# ========================= INTERFACE =========================

class EntryDialog(tk.Toplevel):
    """Janela pra adicionar/editar um marcador (título, página, frase de busca)."""

    def __init__(self, master, titulo_janela, valores_iniciais=None):
        super().__init__(master)
        self.title(titulo_janela)
        self.resizable(False, False)
        self.result = None
        self.transient(master)
        self.grab_set()

        valores_iniciais = valores_iniciais or {"titulo": "", "pagina": "", "frase": ""}

        frm = ttk.Frame(self, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frm, text="Título do marcador:").grid(row=0, column=0, sticky="w", pady=4)
        self.ent_titulo = ttk.Entry(frm, width=45)
        self.ent_titulo.grid(row=0, column=1, pady=4)
        self.ent_titulo.insert(0, valores_iniciais["titulo"])

        ttk.Label(frm, text="Página (nº):").grid(row=1, column=0, sticky="w", pady=4)
        self.ent_pagina = ttk.Entry(frm, width=10)
        self.ent_pagina.grid(row=1, column=1, sticky="w", pady=4)
        self.ent_pagina.insert(0, valores_iniciais["pagina"])

        ttk.Label(frm, text="Frase de busca no PDF\n(usada só pra localizar a\nposição Y exata do título):").grid(
            row=2, column=0, sticky="w", pady=4)
        self.ent_frase = ttk.Entry(frm, width=45)
        self.ent_frase.grid(row=2, column=1, pady=4)
        self.ent_frase.insert(0, valores_iniciais["frase"])

        self.var_topo = tk.BooleanVar(value=not valores_iniciais["frase"].strip())
        chk = ttk.Checkbutton(
            frm, text="Abrir no topo da página (ignora a frase de busca)",
            variable=self.var_topo, command=self._toggle_topo
        )
        chk.grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 8))

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=2, pady=(4, 0))
        ttk.Button(btns, text="OK", command=self._ok).pack(side="left", padx=4)
        ttk.Button(btns, text="Cancelar", command=self.destroy).pack(side="left", padx=4)

        self._toggle_topo()  # aplica o estado inicial do checkbox no campo de frase

        self.ent_titulo.focus_set()
        self.bind("<Return>", lambda e: self._ok())
        self.wait_window(self)

    def _toggle_topo(self):
        if self.var_topo.get():
            self.ent_frase.configure(state="disabled")
        else:
            self.ent_frase.configure(state="normal")

    def _ok(self):
        titulo = self.ent_titulo.get().strip()
        pagina = self.ent_pagina.get().strip()
        frase = "" if self.var_topo.get() else self.ent_frase.get().strip()

        if not titulo:
            messagebox.showerror("Erro", "O título do marcador não pode ficar vazio.", parent=self)
            return
        if not pagina.isdigit():
            messagebox.showerror("Erro", "A página precisa ser um número inteiro (ex.: 1, 2, 3...).", parent=self)
            return

        self.result = {"titulo": titulo, "pagina": pagina, "frase": frase}
        self.destroy()


class PreviewPanel(ttk.Frame):
    """Painel de pré-visualização do PDF, embutido na janela principal,
    com seleção manual de texto por arrasto e botão para fechar (✕)."""

    def __init__(self, master_app, caminho_pdf):
        super().__init__(master_app, relief="groove", borderwidth=2)
        self.master_app = master_app
        self.doc = None

        try:
            self.doc = fitz.open(caminho_pdf)
        except Exception as e:
            messagebox.showerror("Erro ao abrir PDF", str(e))
            return

        self.pagina_atual = 0  # 0-indexado
        self.zoom = 1.4
        self.words = []
        self.tk_img = None
        self.sel_start = None
        self.rect_id = None
        self.selected_text = ""
        self.selected_top = None
        self.selected_height = None

        self._montar_ui()
        self._render_pagina()

    def fechar(self):
        if self.doc:
            self.doc.close()
            self.doc = None
        self.destroy()

    # ---------- construção da UI ----------

    def _montar_ui(self):
        header = ttk.Frame(self)
        header.pack(fill="x", padx=6, pady=(4, 0))
        ttk.Label(header, text="Visualizar PDF — arraste sobre o texto pra selecionar",
                  font=("TkDefaultFont", 9, "bold")).pack(side="left")
        ttk.Button(header, text="✕", width=3, command=self.master_app.fechar_preview).pack(side="right")

        nav = ttk.Frame(self)
        nav.pack(fill="x", padx=6, pady=4)

        ttk.Button(nav, text="< Página anterior", command=self._pag_anterior).pack(side="left")
        self.lbl_pagina = ttk.Label(nav, text="")
        self.lbl_pagina.pack(side="left", padx=10)
        ttk.Button(nav, text="Próxima página >", command=self._pag_seguinte).pack(side="left")

        ttk.Label(nav, text="   Ir para página:").pack(side="left", padx=(20, 2))
        self.ent_ir = ttk.Entry(nav, width=5)
        self.ent_ir.pack(side="left")
        ttk.Button(nav, text="Ir", command=self._ir_para_pagina).pack(side="left", padx=4)

        ttk.Button(nav, text="Zoom +", command=lambda: self._alterar_zoom(0.2)).pack(side="right", padx=2)
        ttk.Button(nav, text="Zoom -", command=lambda: self._alterar_zoom(-0.2)).pack(side="right", padx=2)

        frm_canvas = ttk.Frame(self)
        frm_canvas.pack(fill="both", expand=True, padx=6, pady=(0, 4))

        self.canvas = tk.Canvas(frm_canvas, bg="#808080", cursor="cross", height=360)
        vscroll = ttk.Scrollbar(frm_canvas, orient="vertical", command=self.canvas.yview)
        hscroll = ttk.Scrollbar(frm_canvas, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        vscroll.grid(row=0, column=1, sticky="ns")
        hscroll.grid(row=1, column=0, sticky="ew")
        frm_canvas.rowconfigure(0, weight=1)
        frm_canvas.columnconfigure(0, weight=1)

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        frm_sel = ttk.Frame(self)
        frm_sel.pack(fill="x", padx=6, pady=(0, 6))

        self.lbl_selecionado = ttk.Label(
            frm_sel,
            text="(nada selecionado — arraste um retângulo sobre o texto na página)",
            wraplength=780, foreground="#555"
        )
        self.lbl_selecionado.pack(fill="x", pady=(0, 4))

        frm_btns = ttk.Frame(frm_sel)
        frm_btns.pack(fill="x")
        ttk.Button(frm_btns, text="+ Adicionar como item principal",
                   command=self._add_principal).pack(side="left", padx=(0, 4))
        ttk.Button(frm_btns, text="+ Adicionar como subitem do selecionado na árvore",
                   command=self._add_subitem).pack(side="left", padx=4)

    # ---------- renderização / navegação ----------

    def _render_pagina(self):
        page = self.doc[self.pagina_atual]
        mat = fitz.Matrix(self.zoom, self.zoom)
        pix = page.get_pixmap(matrix=mat)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        self.tk_img = ImageTk.PhotoImage(img)

        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.tk_img)
        self.canvas.configure(scrollregion=(0, 0, pix.width, pix.height))

        # x0, y0, x1, y1, texto, block_no, line_no, word_no
        self.words = page.get_text("words")
        self.lbl_pagina.config(text=f"Página {self.pagina_atual + 1} de {len(self.doc)}")
        self._limpar_selecao()

    def _pag_anterior(self):
        if self.pagina_atual > 0:
            self.pagina_atual -= 1
            self._render_pagina()

    def _pag_seguinte(self):
        if self.pagina_atual < len(self.doc) - 1:
            self.pagina_atual += 1
            self._render_pagina()

    def _ir_para_pagina(self):
        val = self.ent_ir.get().strip()
        if val.isdigit():
            n = int(val)
            if 1 <= n <= len(self.doc):
                self.pagina_atual = n - 1
                self._render_pagina()
            else:
                messagebox.showerror("Página inválida", f"Digite um número entre 1 e {len(self.doc)}.")

    def _alterar_zoom(self, delta):
        novo = round(self.zoom + delta, 2)
        if 0.6 <= novo <= 3.0:
            self.zoom = novo
            self._render_pagina()

    # ---------- seleção por arrasto ----------

    def _limpar_selecao(self):
        self.selected_text = ""
        self.selected_top = None
        self.selected_height = None
        self.lbl_selecionado.config(
            text="(nada selecionado — arraste um retângulo sobre o texto na página)",
            foreground="#555"
        )
        if self.rect_id:
            self.canvas.delete(self.rect_id)
            self.rect_id = None

    def _on_press(self, event):
        self.sel_start = (self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        if self.rect_id:
            self.canvas.delete(self.rect_id)
        self.rect_id = self.canvas.create_rectangle(
            *self.sel_start, *self.sel_start, outline="#e63946", width=2, dash=(4, 2)
        )

    def _on_drag(self, event):
        if not self.sel_start:
            return
        x0, y0 = self.sel_start
        x1, y1 = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        self.canvas.coords(self.rect_id, x0, y0, x1, y1)

    def _on_release(self, event):
        if not self.sel_start:
            return
        x0, y0 = self.sel_start
        x1, y1 = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        self.sel_start = None
        rx0, rx1 = sorted((x0, x1))
        ry0, ry1 = sorted((y0, y1))

        if abs(rx1 - rx0) < 3 and abs(ry1 - ry0) < 3:
            self._limpar_selecao()
            return

        pdf_x0, pdf_x1 = rx0 / self.zoom, rx1 / self.zoom
        pdf_y0, pdf_y1 = ry0 / self.zoom, ry1 / self.zoom

        selecionadas = []
        for w in self.words:
            wx0, wy0, wx1, wy1, texto = w[0], w[1], w[2], w[3], w[4]
            cx, cy = (wx0 + wx1) / 2, (wy0 + wy1) / 2
            if pdf_x0 <= cx <= pdf_x1 and pdf_y0 <= cy <= pdf_y1:
                selecionadas.append(w)

        if not selecionadas:
            self._limpar_selecao()
            self.lbl_selecionado.config(text="Nenhuma palavra encontrada nessa área — tente de novo.",
                                         foreground="#a00")
            return

        texto_final = " ".join(w[4] for w in selecionadas)
        top_exato = min(w[1] for w in selecionadas)

        self.selected_text = texto_final
        self.selected_top = top_exato
        self.selected_height = self.doc[self.pagina_atual].rect.height

        self.lbl_selecionado.config(text=f'"{texto_final}"  (página {self.pagina_atual + 1})', foreground="black")
        self.canvas.coords(self.rect_id, rx0, ry0, rx1, ry1)

    # ---------- envio pra árvore principal ----------

    def _add_principal(self):
        self._adicionar(parent="")

    def _add_subitem(self):
        sel = self.master_app.tree.selection()
        if not sel:
            messagebox.showinfo(
                "Selecione um item",
                "Selecione, na árvore de marcadores, o item que vai ser o \"pai\" do novo subitem."
            )
            return
        self._adicionar(parent=sel[0])

    def _adicionar(self, parent):
        if not self.selected_text:
            messagebox.showinfo(
                "Nada selecionado",
                "Arraste um retângulo sobre o texto que você quer usar como marcador."
            )
            return
        self.master_app.adicionar_item_da_preview(
            parent=parent,
            titulo=self.selected_text,
            pagina=self.pagina_atual + 1,
            frase=self.selected_text,
            top_exato=self.selected_top,
            altura_pagina=self.selected_height,
        )


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Marcadores de PDF")
        self.geometry("820x780")
        self.minsize(700, 560)

        self.caminho_entrada = tk.StringVar(value="")
        self.pasta_saida = tk.StringVar(value="")
        self.margem = tk.StringVar(value="20")
        self._proximo_id = 0

        # iid da árvore -> {"top": float, "altura_pagina": float}
        # guarda a posição exata dos itens criados via pré-visualização
        self.extra_pos = {}
        self.preview_panel = None

        # estado do arrastar-e-soltar na árvore
        self._drag_iid = None
        self._drag_start_x = None

        self._montar_interface()

    # ---------- construção da UI ----------

    def _montar_interface(self):
        pad = {"padx": 10, "pady": 6}

        # Arquivo de entrada
        frm_top = ttk.Frame(self)
        frm_top.pack(fill="x", **pad)

        ttk.Label(frm_top, text="PDF de entrada:").grid(row=0, column=0, sticky="w")
        ttk.Entry(frm_top, textvariable=self.caminho_entrada, state="readonly", width=50).grid(
            row=0, column=1, sticky="ew", padx=6)
        ttk.Button(frm_top, text="Escolher...", command=self._escolher_entrada).grid(row=0, column=2)
        ttk.Button(frm_top, text="Visualizar PDF e marcar texto",
                   command=self._abrir_preview).grid(row=0, column=3, padx=(6, 0))

        ttk.Label(frm_top, text="Pasta de saída:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(frm_top, textvariable=self.pasta_saida, state="readonly", width=50).grid(
            row=1, column=1, sticky="ew", padx=6, pady=(6, 0))
        ttk.Button(frm_top, text="Escolher...", command=self._escolher_saida).grid(row=1, column=2, pady=(6, 0))

        frm_top.columnconfigure(1, weight=1)

        # Árvore de marcadores (guardamos a referência ANTES de criar o preview,
        # pra poder inserir o painel de preview logo acima dela)
        frm_tree = ttk.LabelFrame(self, text="Estrutura de marcadores  "
                                              "(clique no título pra renomear · arraste pra reordenar/mudar de nível)")
        self.frm_tree = frm_tree
        frm_tree.pack(fill="both", expand=True, **pad)

        cols = ("pagina", "frase")
        self.tree = ttk.Treeview(frm_tree, columns=cols, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Título do marcador")
        self.tree.heading("pagina", text="Página")
        self.tree.heading("frase", text="Frase de busca")
        self.tree.column("#0", width=360)
        self.tree.column("pagina", width=70, anchor="center")
        self.tree.column("frase", width=240)
        self.tree.grid(row=0, column=0, sticky="nsew")

        vscroll = ttk.Scrollbar(frm_tree, orient="vertical", command=self.tree.yview)
        hscroll = ttk.Scrollbar(frm_tree, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
        vscroll.grid(row=0, column=1, sticky="ns")
        hscroll.grid(row=1, column=0, sticky="ew")

        frm_tree.rowconfigure(0, weight=1)
        frm_tree.columnconfigure(0, weight=1)

        frm_btns = ttk.Frame(frm_tree)
        frm_btns.grid(row=0, column=2, rowspan=2, sticky="n", padx=8, pady=6)

        ttk.Button(frm_btns, text="+ Item principal", command=self._add_root).pack(fill="x", pady=2)
        ttk.Button(frm_btns, text="+ Subitem", command=self._add_child).pack(fill="x", pady=2)
        ttk.Button(frm_btns, text="Editar", command=self._edit_selected).pack(fill="x", pady=2)
        ttk.Button(frm_btns, text="Remover", command=self._remove_selected).pack(fill="x", pady=2)
        ttk.Separator(frm_btns, orient="horizontal").pack(fill="x", pady=8)
        ttk.Button(frm_btns, text="Mover ▲", command=lambda: self._move(-1)).pack(fill="x", pady=2)
        ttk.Button(frm_btns, text="Mover ▼", command=lambda: self._move(1)).pack(fill="x", pady=2)
        ttk.Separator(frm_btns, orient="horizontal").pack(fill="x", pady=8)
        ttk.Button(frm_btns, text="Salvar estrutura (.json)", command=self._salvar_estrutura).pack(fill="x", pady=2)
        ttk.Button(frm_btns, text="Carregar estrutura (.json)", command=self._carregar_estrutura).pack(fill="x", pady=2)

        # eventos de clique/arrasto e clique duplo pra renomear
        self.tree.bind("<ButtonPress-1>", self._on_tree_press, add="+")
        self.tree.bind("<ButtonRelease-1>", self._on_tree_release, add="+")
        self.tree.bind("<Double-1>", self._iniciar_rename, add="+")

        # Margem + gerar
        frm_bottom = ttk.Frame(self)
        frm_bottom.pack(fill="x", **pad)

        ttk.Label(frm_bottom, text="Margem (pontos):").pack(side="left")
        ttk.Entry(frm_bottom, textvariable=self.margem, width=6).pack(side="left", padx=(4, 16))
        ttk.Button(frm_bottom, text="Gerar PDF com marcadores", command=self._gerar).pack(side="left")

        # Log
        frm_log = ttk.LabelFrame(self, text="Status")
        frm_log.pack(fill="both", **pad)
        self.txt_log = tk.Text(frm_log, height=6, state="disabled", wrap="word")
        self.txt_log.pack(fill="both", expand=True, padx=6, pady=6)

    # ---------- ações de arquivo ----------

    def _escolher_entrada(self):
        caminho = filedialog.askopenfilename(
            title="Escolha o PDF de entrada",
            filetypes=[("Arquivos PDF", "*.pdf")]
        )
        if caminho:
            self.caminho_entrada.set(caminho)
            if not self.pasta_saida.get():
                self.pasta_saida.set(os.path.dirname(caminho))

    def _escolher_saida(self):
        pasta = filedialog.askdirectory(title="Escolha a pasta de saída")
        if pasta:
            self.pasta_saida.set(pasta)

    # ---------- pré-visualização embutida ----------

    def _abrir_preview(self):
        entrada = self.caminho_entrada.get().strip()
        if not entrada:
            messagebox.showinfo("Escolha um PDF", "Primeiro escolha o PDF de entrada.")
            return

        # fecha uma pré-visualização anterior (se houver) antes de abrir outra
        if self.preview_panel:
            self.preview_panel.fechar()
            self.preview_panel = None

        self.preview_panel = PreviewPanel(self, entrada)
        if self.preview_panel.doc is None:
            # falhou ao abrir o PDF — não exibe o painel
            self.preview_panel = None
            return
        # insere o painel LOGO ACIMA da caixa "Estrutura de marcadores"
        self.preview_panel.pack(fill="both", expand=False, padx=10, pady=(0, 6), before=self.frm_tree)

    def fechar_preview(self):
        if self.preview_panel:
            self.preview_panel.fechar()
            self.preview_panel = None

    # ---------- ações da árvore ----------

    def _novo_id(self):
        self._proximo_id += 1
        return f"item{self._proximo_id}"

    def _add_root(self):
        self._add_item(parent="")

    def _add_child(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Selecione um item", "Selecione o item que vai ser o \"pai\" do novo subitem.")
            return
        self._add_item(parent=sel[0])

    def _add_item(self, parent):
        dlg = EntryDialog(self, "Adicionar marcador")
        if dlg.result is None:
            return
        r = dlg.result
        iid = self._novo_id()
        self.tree.insert(parent, "end", iid=iid, text=r["titulo"], values=(r["pagina"], r["frase"]))
        if parent:
            self.tree.item(parent, open=True)
        self.tree.selection_set(iid)

    def adicionar_item_da_preview(self, parent, titulo, pagina, frase, top_exato, altura_pagina):
        """Chamado pelo PreviewPanel quando o usuário confirma uma seleção de texto."""
        dlg = EntryDialog(
            self, "Adicionar marcador (da pré-visualização)",
            valores_iniciais={"titulo": titulo, "pagina": str(pagina), "frase": frase}
        )
        if dlg.result is None:
            return
        r = dlg.result
        iid = self._novo_id()
        self.tree.insert(parent, "end", iid=iid, text=r["titulo"], values=(r["pagina"], r["frase"]))
        if parent:
            self.tree.item(parent, open=True)
        self.tree.selection_set(iid)

        # só mantém a posição exata se a frase e a página não foram alteradas no diálogo
        if r["frase"] == frase and r["pagina"] == str(pagina):
            self.extra_pos[iid] = {"top": top_exato, "altura_pagina": altura_pagina}

        self._log(f'Marcador "{r["titulo"]}" adicionado (posição exata da seleção).')

    def _edit_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Selecione um item", "Selecione o marcador que deseja editar.")
            return
        iid = sel[0]
        titulo = self.tree.item(iid, "text")
        pagina, frase = self.tree.item(iid, "values")
        dlg = EntryDialog(self, "Editar marcador",
                           valores_iniciais={"titulo": titulo, "pagina": str(pagina), "frase": frase})
        if dlg.result is None:
            return
        r = dlg.result
        self.tree.item(iid, text=r["titulo"], values=(r["pagina"], r["frase"]))

        # se a frase ou a página mudaram, a posição exata guardada não vale mais
        if iid in self.extra_pos and (r["frase"] != frase or r["pagina"] != str(pagina)):
            del self.extra_pos[iid]

    def _remove_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        n_filhos = len(self.tree.get_children(iid))
        if n_filhos and not messagebox.askyesno(
                "Remover", f"Este item tem {n_filhos} subitem(ns) direto(s). Remover tudo?"):
            return
        self._remover_extra_pos_recursivo(iid)
        self.tree.delete(iid)

    def _remover_extra_pos_recursivo(self, iid):
        self.extra_pos.pop(iid, None)
        for filho in self.tree.get_children(iid):
            self._remover_extra_pos_recursivo(filho)

    def _move(self, direcao):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        parent = self.tree.parent(iid)
        siblings = self.tree.get_children(parent)
        idx = siblings.index(iid)
        novo_idx = idx + direcao
        if 0 <= novo_idx < len(siblings):
            self.tree.move(iid, parent, novo_idx)

    # ---------- renomear clicando no título ----------

    def _iniciar_rename(self, event):
        iid = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)
        if not iid or col != "#0":
            return

        bbox = self.tree.bbox(iid, column="#0")
        if not bbox:
            return
        x, y, w, h = bbox

        valor_atual = self.tree.item(iid, "text")
        entry = tk.Entry(self.tree)
        entry.place(x=x, y=y, width=w, height=h)
        entry.insert(0, valor_atual)
        entry.focus_set()
        entry.select_range(0, "end")

        def confirmar(event=None):
            novo = entry.get().strip()
            if novo:
                self.tree.item(iid, text=novo)
            entry.destroy()

        def cancelar(event=None):
            entry.destroy()

        entry.bind("<Return>", confirmar)
        entry.bind("<FocusOut>", confirmar)
        entry.bind("<Escape>", cancelar)

    # ---------- arrastar-e-soltar (reordenar / mudar de nível) ----------

    def _on_tree_press(self, event):
        # ignora clique em cabeçalho ou fora de qualquer linha
        if self.tree.identify_region(event.x, event.y) not in ("tree", "cell"):
            self._drag_iid = None
            return
        iid = self.tree.identify_row(event.y)
        self._drag_iid = iid if iid else None
        self._drag_start_x = event.x

    def _on_tree_release(self, event):
        dragged = self._drag_iid
        self._drag_iid = None
        if not dragged:
            return

        target = self.tree.identify_row(event.y)
        if not target or target == dragged:
            return
        if self._e_descendente(dragged, target):
            messagebox.showwarning("Não permitido", "Não é possível mover um item pra dentro dele mesmo.")
            return

        dx = event.x - (self._drag_start_x or event.x)
        NIVEL_PX = 24  # sensibilidade horizontal pra promover/rebaixar nível

        if dx > NIVEL_PX:
            # arrastou bem pra DIREITA: vira filho do item onde soltou
            novo_pai = target
            novo_index = len(self.tree.get_children(target))
        elif dx < -NIVEL_PX:
            # arrastou bem pra ESQUERDA: sobe um nível (vira irmão do pai do alvo)
            pai_do_alvo = self.tree.parent(target)
            novo_pai = pai_do_alvo
            irmaos = self.tree.get_children(pai_do_alvo)
            novo_index = (irmaos.index(target) + 1) if target in irmaos else len(irmaos)
        else:
            # soltou perto do alvo sem arrasto lateral forte: vira irmão dele,
            # antes ou depois dependendo de onde exatamente soltou
            novo_pai = self.tree.parent(target)
            irmaos = self.tree.get_children(novo_pai)
            idx_alvo = irmaos.index(target)
            bbox = self.tree.bbox(target)
            depois = True
            if bbox:
                _, y, _, h = bbox
                depois = event.y > y + h / 2
            novo_index = idx_alvo + (1 if depois else 0)

        # corrige off-by-one quando o item já está entre os irmãos do novo pai
        pai_atual = self.tree.parent(dragged)
        if pai_atual == novo_pai:
            idx_atual = list(self.tree.get_children(novo_pai)).index(dragged)
            if idx_atual < novo_index:
                novo_index -= 1

        self.tree.move(dragged, novo_pai, novo_index)
        if novo_pai:
            self.tree.item(novo_pai, open=True)

    def _e_descendente(self, ancestral, possivel_descendente):
        if ancestral == possivel_descendente:
            return True
        p = self.tree.parent(possivel_descendente)
        while p:
            if p == ancestral:
                return True
            p = self.tree.parent(p)
        return False

    # ---------- salvar/carregar estrutura ----------

    def _estrutura_para_json(self, parent=""):
        itens = []
        for iid in self.tree.get_children(parent):
            titulo = self.tree.item(iid, "text")
            pagina, frase = self.tree.item(iid, "values")
            no = {
                "titulo": titulo,
                "pagina": pagina,
                "frase": frase,
                "filhos": self._estrutura_para_json(iid),
            }
            if iid in self.extra_pos:
                no["top_exato"] = self.extra_pos[iid]["top"]
                no["altura_pagina"] = self.extra_pos[iid]["altura_pagina"]
            itens.append(no)
        return itens

    def _json_para_estrutura(self, itens, parent=""):
        for it in itens:
            iid = self._novo_id()
            self.tree.insert(parent, "end", iid=iid, text=it["titulo"],
                              values=(it["pagina"], it.get("frase", "")))
            if it.get("top_exato") is not None:
                self.extra_pos[iid] = {
                    "top": it["top_exato"],
                    "altura_pagina": it.get("altura_pagina"),
                }
            self._json_para_estrutura(it.get("filhos", []), iid)

    def _salvar_estrutura(self):
        caminho = filedialog.asksaveasfilename(
            title="Salvar estrutura de marcadores",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")]
        )
        if not caminho:
            return
        dados = self._estrutura_para_json()
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        self._log(f"Estrutura salva em: {caminho}")

    def _carregar_estrutura(self):
        caminho = filedialog.askopenfilename(
            title="Carregar estrutura de marcadores",
            filetypes=[("JSON", "*.json")]
        )
        if not caminho:
            return
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
        for iid in self.tree.get_children(""):
            self._remover_extra_pos_recursivo(iid)
            self.tree.delete(iid)
        self._json_para_estrutura(dados)
        self._log(f"Estrutura carregada de: {caminho}")

    # ---------- geração do PDF ----------

    def _coletar_estrutura_tree(self, parent=""):
        itens = []
        for iid in self.tree.get_children(parent):
            titulo = self.tree.item(iid, "text")
            pagina, frase = self.tree.item(iid, "values")
            extra = self.extra_pos.get(iid, {})
            itens.append({
                "id": iid,
                "titulo": titulo,
                "pagina": int(pagina),
                "frase": frase,
                "top_exato": extra.get("top"),
                "altura_pagina": extra.get("altura_pagina"),
                "filhos": self._coletar_estrutura_tree(iid),
            })
        return itens

    def _log(self, msg):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")
        self.update_idletasks()

    def _gerar(self):
        entrada = self.caminho_entrada.get().strip()
        pasta_saida = self.pasta_saida.get().strip()

        if not entrada:
            messagebox.showerror("Erro", "Escolha o PDF de entrada.")
            return
        if not pasta_saida:
            messagebox.showerror("Erro", "Escolha a pasta de saída.")
            return
        if not self.tree.get_children(""):
            messagebox.showerror("Erro", "Adicione pelo menos um marcador.")
            return
        try:
            margem = float(self.margem.get())
        except ValueError:
            messagebox.showerror("Erro", "Margem inválida.")
            return

        estrutura = self._coletar_estrutura_tree()
        saida = os.path.join(pasta_saida, os.path.basename(entrada))

        try:
            gerar_pdf_com_marcadores(entrada, saida, estrutura, margem, log=self._log)
            messagebox.showinfo("Concluído", f"PDF gerado com sucesso:\n{saida}")
        except Exception as e:
            self._log(f"[ERRO] {e}")
            messagebox.showerror("Erro ao gerar PDF", str(e))


if __name__ == "__main__":
    App().mainloop()
