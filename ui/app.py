"""
Janela principal do aplicativo de marcadores de PDF.

Monta a interface (escolha de arquivo/pasta, árvore de marcadores,
botões, área de status), cuida da árvore (adicionar, editar, remover,
mover, renomear clicando, arrastar-e-soltar), abre/fecha o
PreviewPanel, salva/carrega estrutura em .json, e chama
core.bookmarks.gerar_pdf_com_marcadores() para gerar o PDF final.
"""

import json
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from core.bookmarks import gerar_pdf_com_marcadores
from ui.entry_dialog import EntryDialog
from ui.preview_panel import PreviewPanel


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
