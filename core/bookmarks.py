"""
Lógica de geração de marcadores (bookmarks) em PDF.

Este módulo NÃO depende de Tkinter nem de nenhuma interface gráfica —
pode ser testado ou reaproveitado sozinho (por exemplo, num script de
linha de comando).
"""

import os
import re

from pypdf import PdfReader, PdfWriter
from pypdf.generic import Fit
import pdfplumber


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
    """
    Função principal: recebe o caminho do PDF de entrada, o caminho de
    saída, a estrutura de marcadores (lista de dicts com 'id', 'titulo',
    'pagina', 'frase', 'top_exato', 'altura_pagina' e 'filhos') e a
    margem em pontos, e gera o PDF com os marcadores.
    """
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
