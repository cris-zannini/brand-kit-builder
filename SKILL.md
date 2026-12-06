---
name: brand-kit-do-logo
description: Monta um brand kit completo a partir de UM único arquivo de logo (SVG, PNG ou JPG), para quem já tem a marca pronta mas nenhum manual. Extrai as cores, gera paleta para telas (nomes do shadcn/ui) com contraste verificado, versões do logo (negativa e uma cor), regras de uso e aplicações, e mostra visualmente o que foi identificado, o que é sugestão, o que falta e o que está inconsistente. Entrega um brandkit.html com botão Exportar PDF, BRAND.md e tokens.css. Use quando a pessoa disser "tenho só o logo", "monta o brand kit / manual da marca / guia de marca a partir deste logo", ou enviar um logo pedindo identidade visual organizada.
license: MIT
metadata:
  author: Cristiano Zannini
---

# Brand kit a partir do logo

A pessoa tem uma marca pronta, mas só um arquivo de logo. Esta skill tira do logo tudo o que
ele pode dar, propõe o resto e deixa **claro e visível** o que ainda falta. Não invente o que
um logo não diz (slogan, voz, público): marque como pendente.

Responda à pessoa na língua dela. Os textos do kit são em português do Brasil.

## Os quatro status

Todo item do kit tem um status, e o HTML mostra cada um com uma marca visual diferente:

| Status | Quando usar | No HTML |
|---|---|---|
| `identificado` | Veio do logo, sem dúvida (cores, fonte declarada no SVG, proporção) | selo verde ✓ |
| `sugerido` | Derivado ou proposto por você (paleta, área de proteção, escala) | selo azul ◆ |
| `pendente` | Um logo não traz essa informação | caixa tracejada com "Como resolver" |
| `atencao` | Inconsistência ou problema (cores quase iguais, logo pequeno, sem vetor) | caixa amarela |

Nunca promova um item para `identificado` sem prova. Se você deduziu, é `sugerido`.

## Fluxo

### 1. Receber o logo

Peça só o que é indispensável: **o arquivo do logo** e **o nome da marca**. Se a pessoa já
disser a cor principal, o slogan ou a fonte, use; não faça um questionário.

Pasta de saída: `brand-kit-<nome-em-minúsculas>/` ao lado do logo (ou onde a pessoa pedir).

### 2. Analisar

```bash
python3 <pasta-da-skill>/scripts/brandkit.py iniciar <logo> --nome "Nome da Marca" --saida <pasta>
```

Opcionais: `--primaria "#hex"` e `--secundaria "#hex"` quando a pessoa disser quais são as cores
oficiais (substitui a escolha automática).

- SVG funciona só com Python 3.9+ e a biblioteca padrão.
- PNG/JPG precisam do Pillow. Se faltar: `python3 -m pip install --user pillow`.
- Para pesar as cores de um SVG pela área, o script rasteriza com `cairosvg` ou, no macOS,
  `qlmanage`. Sem nenhum dos dois, conta as cores declaradas, sem peso.

O comando grava `<pasta>/brand.json` e `<pasta>/assets/` (original + versões geradas) e imprime
um resumo. Leia o resumo.

### 3. Olhar o logo e as versões (obrigatório)

O script mede; você vê. Abra com a ferramenta Read o logo original e cada arquivo em
`<pasta>/assets/` (para SVG, se a ferramenta não mostrar a imagem, rasterize com
`qlmanage -t -s 600 -o <tmp> arquivo.svg` no macOS ou `cairosvg`). Depois edite o `brand.json`:

- **Versões monocromáticas e negativa:** formas de cores diferentes que se sobrepõem viram uma
  mancha só (ex.: um quadrado amarelo dentro de um círculo azul some na versão branca). Se isso
  acontecer, troque o `status` da versão para `atencao` e escreva na `nota` o que sumiu e que um
  designer precisa redesenhar essa versão. Se a versão estiver boa, apague o "Confira: ..." da nota.
- **Tipografia dos títulos:** se o SVG não declarou a fonte, tente reconhecê-la pelo desenho das
  letras. Se tiver confiança, preencha `tipografia.titulos.valor` com
  `{"familia": "...", "google_fonts": true|false, "pesos": [...]}` e status `sugerido`, com uma
  nota dizendo que é uma identificação visual a confirmar. Se não souber, deixe `pendente`.
  Marque `google_fonts: true` sempre que a família existir no Google Fonts (inclusive quando veio
  do SVG): o HTML carrega a fonte e mostra as amostras com ela.
- **Fonte do texto:** se a fonte dos títulos for boa para leitura longa, pode sugerir a mesma;
  senão, sugira uma do Google Fonts que combine (status `sugerido`).
- **Símbolo / favicon:** se o logo tiver um símbolo separável e for SVG, recorte-o num SVG
  quadrado em `<pasta>/assets/logo-simbolo.svg` (copie os elementos do símbolo e ajuste o
  `viewBox`), confira com Read, e preencha `logo.simbolo.valor` com `"assets/logo-simbolo.svg"`,
  status `sugerido`. Senão, deixe `pendente`.
- **Forma:** `forma.raio.valor` deve conversar com o logo: cantos retos → `0.25rem` ou `0`;
  formas redondas → `0.75rem` ou mais. Ajuste a nota explicando o motivo.
- **Inconsistências que você enxergar** (logo cortado, serrilhado, fundo sujo, texto ilegível
  pequeno, cor diferente entre partes que deveriam ser iguais): acrescente em
  `pendencias_extras`:
  ```json
  {"secao": "Logo", "item": "Título curto", "tipo": "atencao",
   "descricao": "O que está errado.", "como_resolver": "O que fazer."}
  ```

Edite o JSON com cuidado (é JSON válido; não apague chaves). Não mexa em `tokens` à mão sem
motivo; se mexer, o passo seguinte recalcula o contraste.

Se a pessoa deu informações (slogan, posicionamento, voz, estilo de foto), preencha os campos
correspondentes com status `identificado` (veio da pessoa) e o texto dela.

### 4. Montar

```bash
python3 <pasta-da-skill>/scripts/brandkit.py montar <pasta>
```

Gera, na pasta:

- `brandkit.html`: arquivo único, abre offline, com o botão **Exportar PDF** fixo no topo.
  Seções: Visão geral (resumo + "O que falta"), Logo, Cores, Tipografia, Forma, Voz, Imagens,
  Aplicações, Arquivos.
- `BRAND.md`: o mesmo conteúdo em texto, para pessoas e agentes de IA.
- `tokens.css`: `:root` e `.dark` com os nomes de variável do shadcn/ui, pronto para colar em
  `app/globals.css` (compatível com a skill `design-system-nova-marca`).

O resumo final deve dizer `Contraste reprovado: 0`. Se não disser, ajuste os tokens reprovados
no `brand.json` e rode `montar` de novo.

### 5. Verificar

Abra o `brandkit.html` no navegador (se houver ferramenta de navegador; `file://` pode ser
bloqueado, então sirva a pasta com `python3 -m http.server 8765 --bind 127.0.0.1`). Confira:

- nenhuma imagem quebrada, nenhum erro no console;
- a fonte dos títulos aparece nas amostras (se for do Google Fonts);
- as versões do logo estão corretas sobre seus fundos.

Para conferir o PDF sem clicar no botão (Chrome instalado):

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu \
  --no-pdf-header-footer --virtual-time-budget=4000 \
  --print-to-pdf=<pasta>/brandkit.pdf http://127.0.0.1:8765/brandkit.html
```

Leia algumas páginas do PDF para ver se nada saiu cortado.

### 6. Entregar

Diga à pessoa, em poucas linhas:

1. onde está o `brandkit.html` e que o botão **Exportar PDF** gera o PDF (no diálogo de
   impressão, escolher "Salvar como PDF");
2. quantos itens ficaram em cada status;
3. os itens de **atenção** primeiro, um por linha, com o que fazer;
4. os **pendentes** mais importantes (normalmente: Pantone, fonte do texto, slogan, voz) e que
   ela pode responder ali mesmo, que você atualiza o kit.

Quando ela responder, edite o `brand.json` (status `identificado` para o que veio dela) e rode
`montar` de novo.

## Limites honestos

- **CMYK** é conversão automática, sempre `sugerido`: a gráfica deve validar com prova de cor.
- **Pantone** não se calcula; fica `pendente` até alguém consultar um catálogo.
- **Logo raster** (PNG/JPG) não vira vetor de verdade: o kit marca a falta do vetor como
  pendência. As versões geradas de PNG transparente são recoloridas; de arquivo com fundo
  sólido (JPG), não há como gerar a negativa, e o kit marca isso como pendente.
- **Gradientes** viram cor chapada nas versões negativa e de uma cor; confira se o desenho
  continua legível.
