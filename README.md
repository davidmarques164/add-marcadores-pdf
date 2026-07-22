# Marcadores de PDF

Aplicativo desktop (Tkinter) para adicionar marcadores (bookmarks) a qualquer
PDF, com posicionamento exato do marcador no texto — não apenas no topo da
página.

## Funcionalidades

- Escolha o PDF de entrada e a pasta de saída (o arquivo gerado mantém o
  mesmo nome do original).
- Monte a estrutura de marcadores manualmente, com quantos níveis de
  subitem forem necessários (item principal → subitem → sub-subitem...).
- Pré-visualize o PDF **dentro da própria janela** e marque o texto
  arrastando o mouse sobre ele — o app guarda a posição exata do texto
  selecionado, sem precisar buscar por ele depois.
- Clique duas vezes no título de um marcador na árvore para renomeá-lo.
- Arraste itens na árvore para reordenar; arraste bem para a direita para
  torná-lo subitem do item onde soltar, ou bem para a esquerda para subir
  um nível.
- Marque a opção "Abrir no topo da página" quando não quiser ancorar num
  texto específico.
- Salve e carregue a estrutura de marcadores em um arquivo `.json`, para
  reaproveitar ou editar depois.

## Instalação

1. Instale o [Python 3](https://www.python.org/downloads/) (marque a opção
   "Add Python to PATH" durante a instalação no Windows).

2. Instale as dependências:

   ```bash
   pip install -r requirements.txt
   ```

   No Linux, o Tkinter às vezes precisa ser instalado separadamente:

   ```bash
   sudo apt install python3-tk
   ```

## Estrutura do projeto

```
marcadores_pdf/
├── main.py                  # ponto de entrada — só dá início ao app
├── core/
│   └── bookmarks.py          # lógica de PDF, sem depender de interface
├── ui/
│   ├── entry_dialog.py       # janela de adicionar/editar marcador
│   ├── preview_panel.py      # painel de pré-visualização e seleção de texto
│   └── app.py                 # janela principal
├── requirements.txt
└── README.md
```

## Como usar

Rode a partir da pasta `marcadores_pdf/` (a que contém o `main.py`):

```bash
python3 main.py
```

1. Clique em **"Escolher..."** para selecionar o PDF de entrada.
2. Clique em **"Escolher..."** para selecionar a pasta de saída.
3. Monte os marcadores:
   - manualmente, com **"+ Item principal"** / **"+ Subitem"**; ou
   - clicando em **"Visualizar PDF e marcar texto"** e arrastando sobre o
     texto desejado na página.
4. Clique em **"Gerar PDF com marcadores"**.

O PDF final é salvo na pasta escolhida, com o mesmo nome do arquivo de
entrada.

## Estrutura do arquivo `.json` de marcadores

```json
[
  {
    "titulo": "Capítulo 1 — Introdução",
    "pagina": 1,
    "frase": "Introdução",
    "filhos": [
      {
        "titulo": "1.1 Primeiro tópico",
        "pagina": 1,
        "frase": "Primeiro tópico",
        "filhos": []
      }
    ]
  }
]
```

- `frase` pode ficar vazia (`""`) para o marcador abrir no topo da página.
- `filhos` é uma lista no mesmo formato, permitindo qualquer nível de
  aninhamento.

## Licença

Uso livre.
