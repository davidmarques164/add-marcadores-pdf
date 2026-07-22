"""Janela (Toplevel) para adicionar ou editar um marcador individual."""

import tkinter as tk
from tkinter import ttk, messagebox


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
