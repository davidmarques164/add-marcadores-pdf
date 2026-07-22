"""
Painel de pré-visualização do PDF, embutido na janela principal.

Renderiza a página com PyMuPDF (fitz), permite navegar entre páginas,
dar zoom, e selecionar texto arrastando o mouse — o texto selecionado
(com a posição Y exata) é enviado de volta pra árvore de marcadores da
janela principal (App), via os métodos:

    master_app.tree                        -> ttk.Treeview da janela principal
    master_app.fechar_preview()             -> fecha este painel
    master_app.adicionar_item_da_preview(...) -> recebe a seleção e insere na árvore
"""

import tkinter as tk
from tkinter import ttk, messagebox

import fitz  # PyMuPDF
from PIL import Image, ImageTk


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
