export interface DatosPdfResumen {
  eyebrow?: string
  titulo?: string
  faltantes?: string[]
  campos: Array<{ label: string; value: string }>
  firmasTexto?: string
  avisoLegal?: string
}

interface Rgb {
  r: number
  g: number
  b: number
}

const PALETA = {
  // Marca / acentos modernos
  navy: { r: 0.051, g: 0.169, b: 0.271 } satisfies Rgb, // #0D2B45
  accent: { r: 0.055, g: 0.459, b: 0.722 } satisfies Rgb, // #0E75B8
  cyan: { r: 0.0, g: 0.769, b: 0.784 } satisfies Rgb, // #00C4C8
  violet: { r: 0.431, g: 0.365, b: 0.941 } satisfies Rgb, // #6E5DF0

  // Neutros modernos
  ink: { r: 0.059, g: 0.09, b: 0.165 } satisfies Rgb, // #0F172A
  muted: { r: 0.424, g: 0.478, b: 0.561 } satisfies Rgb, // #6C7A8F
  hairline: { r: 0.894, g: 0.918, b: 0.949 } satisfies Rgb, // #E4EAF2
  surface: { r: 0.965, g: 0.976, b: 0.992 } satisfies Rgb, // #F6F9FD
  surfaceAlt: { r: 0.941, g: 0.961, b: 0.988 } satisfies Rgb, // #F0F5FC

  // Estados
  warnBg: { r: 1.0, g: 0.98, b: 0.925 } satisfies Rgb, // #FFFAD6
  warnBorder: { r: 0.953, g: 0.722, b: 0.184 } satisfies Rgb, // #F3B82F
  warnInk: { r: 0.498, g: 0.247, b: 0.047 } satisfies Rgb, // #7F3F0C

  okBg: { r: 0.933, g: 0.984, b: 0.957 } satisfies Rgb, // #EEFAF4
  okInk: { r: 0.043, g: 0.435, b: 0.275 } satisfies Rgb, // #0B6F46
}

function rgbStr(c: Rgb): string {
  return `${c.r.toFixed(3)} ${c.g.toFixed(3)} ${c.b.toFixed(3)}`
}

function escaparTextoPdf(texto: string): string {
  const normalizado = texto
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/–|—/g, "-")
    .replace(/“|”/g, '"')
    .replace(/‘|’/g, "'")
    .replace(/·/g, "-")
    .replace(/[^\x20-\x7E]/g, " ")

  return normalizado
    .replace(/\\/g, "\\\\")
    .replace(/\(/g, "\\(")
    .replace(/\)/g, "\\)")
}

function envolverTexto(texto: string, maxChars: number): string[] {
  const parrafos = texto.split("\n")
  const resultado: string[] = []

  for (const parrafo of parrafos) {
    const palabras = parrafo.trim().split(/\s+/).filter(Boolean)
    if (palabras.length === 0) {
      resultado.push("")
      continue
    }

    let actual = ""
    for (const palabra of palabras) {
      const candidata = actual ? `${actual} ${palabra}` : palabra
      if (candidata.length <= maxChars) {
        actual = candidata
      } else {
        if (actual) resultado.push(actual)
        actual = palabra
      }
    }
    if (actual) resultado.push(actual)
  }

  return resultado.length > 0 ? resultado : [""]
}

function estimarAnchoTexto(texto: string, fontSize: number, bold = false): number {
  const factor = bold ? 0.53 : 0.48
  return escaparTextoPdf(texto).length * fontSize * factor
}

function dibujarTexto(
  ops: string[],
  texto: string,
  x: number,
  y: number,
  font: "F1" | "F2",
  size: number,
  color: Rgb
): void {
  const limpio = escaparTextoPdf(texto)
  if (!limpio.trim()) return
  ops.push("BT")
  ops.push(`/${font} ${size} Tf`)
  ops.push(`${rgbStr(color)} rg`)
  ops.push(`1 0 0 1 ${x.toFixed(2)} ${y.toFixed(2)} Tm`)
  ops.push(`(${limpio}) Tj`)
  ops.push("ET")
}

function dibujarTextoDerecha(
  ops: string[],
  texto: string,
  rightX: number,
  y: number,
  font: "F1" | "F2",
  size: number,
  color: Rgb
): void {
  const ancho = estimarAnchoTexto(texto, size, font === "F2")
  dibujarTexto(ops, texto, rightX - ancho, y, font, size, color)
}

function dibujarRect(
  ops: string[],
  x: number,
  yBottom: number,
  width: number,
  height: number,
  fillColor?: Rgb,
  strokeColor?: Rgb,
  lineWidth = 0.65
): void {
  ops.push("q")
  ops.push(`${lineWidth.toFixed(2)} w`)
  if (fillColor) ops.push(`${rgbStr(fillColor)} rg`)
  if (strokeColor) ops.push(`${rgbStr(strokeColor)} RG`)
  ops.push(
    `${x.toFixed(2)} ${yBottom.toFixed(2)} ${width.toFixed(2)} ${height.toFixed(2)} re`
  )
  if (fillColor && strokeColor) {
    ops.push("B")
  } else if (fillColor) {
    ops.push("f")
  } else if (strokeColor) {
    ops.push("S")
  }
  ops.push("Q")
}

function dibujarLinea(
  ops: string[],
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  color: Rgb = PALETA.hairline,
  lineWidth = 0.65
): void {
  ops.push("q")
  ops.push(`${lineWidth.toFixed(2)} w`)
  ops.push(`${rgbStr(color)} RG`)
  ops.push(`${x1.toFixed(2)} ${y1.toFixed(2)} m ${x2.toFixed(2)} ${y2.toFixed(2)} l S`)
  ops.push("Q")
}

function dibujarPildora(
  ops: string[],
  texto: string,
  rightX: number,
  centerY: number,
  bgColor: Rgb,
  textColor: Rgb
): void {
  const fontSize = 8
  const padX = 10
  const height = 18
  const textWidth = estimarAnchoTexto(texto, fontSize, true)
  const pillWidth = textWidth + padX * 2
  const xLeft = rightX - pillWidth
  const yBottom = centerY - height / 2

  dibujarRect(ops, xLeft, yBottom, pillWidth, height, bgColor)
  dibujarTexto(
    ops,
    texto,
    xLeft + padX,
    centerY - 2.8,
    "F2",
    fontSize,
    textColor
  )
}

export function descargarResumenPdf(
  datos: DatosPdfResumen,
  nombreArchivo = "resumen-simulacion.pdf"
): void {
  if (typeof window === "undefined") return

  // A4 (595.28 x 841.89 pt)
  const pageWidth = 595.28
  const pageHeight = 841.89
  const marginX = 46
  const contentWidth = pageWidth - marginX * 2
  const bottomLimit = 68
  const topStart = pageHeight - 44

  const tieneFaltantes = Boolean(datos.faltantes && datos.faltantes.length > 0)

  const paginas: string[][] = []
  let ops: string[] = []
  let y = topStart

  const fechaEmision = new Date().toLocaleDateString("es-AR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  })

  const abrirPagina = (numeroPagina: number) => {
    ops = []
    y = topStart

    // Franja superior de 4 pt con acento moderno
    const wCyan = pageWidth * 0.34
    const wViolet = pageWidth * 0.24
    dibujarRect(ops, 0, pageHeight - 4, wCyan, 4, PALETA.cyan)
    dibujarRect(ops, wCyan, pageHeight - 4, wViolet, 4, PALETA.violet)
    dibujarRect(
      ops,
      wCyan + wViolet,
      pageHeight - 4,
      pageWidth - (wCyan + wViolet),
      4,
      PALETA.navy
    )

    if (numeroPagina === 1) {
      dibujarTexto(
        ops,
        datos.eyebrow ?? "SIMULACION DE TRAMITE - RESUMEN",
        marginX,
        y - 10,
        "F2",
        8,
        PALETA.accent
      )
      dibujarTextoDerecha(
        ops,
        fechaEmision,
        pageWidth - marginX,
        y - 10,
        "F1",
        8.5,
        PALETA.muted
      )
      y -= 26

      dibujarTexto(
        ops,
        datos.titulo ?? "Resumen de la simulacion",
        marginX,
        y - 15,
        "F2",
        20,
        PALETA.ink
      )

      dibujarPildora(
        ops,
        tieneFaltantes ? "CON OBSERVACIONES" : "DATOS COMPLETOS",
        pageWidth - marginX,
        y - 11,
        tieneFaltantes ? PALETA.warnBg : PALETA.okBg,
        tieneFaltantes ? PALETA.warnInk : PALETA.okInk
      )

      y -= 32
      dibujarLinea(ops, marginX, y, pageWidth - marginX, y, PALETA.hairline, 0.8)
      y -= 18
    } else {
      dibujarTexto(
        ops,
        `${datos.titulo ?? "Resumen de la simulacion"} · Continuacion`,
        marginX,
        y - 10,
        "F2",
        9.5,
        PALETA.muted
      )
      y -= 18
      dibujarLinea(ops, marginX, y, pageWidth - marginX, y, PALETA.hairline, 0.7)
      y -= 16
    }
  }

  const cerrarPagina = (numeroPagina: number, totalEstimado: number) => {
    dibujarLinea(ops, marginX, 46, pageWidth - marginX, 46, PALETA.hairline, 0.7)
    dibujarTexto(
      ops,
      "Simulacion orientativa · No constituye acto administrativo ni aprobacion",
      marginX,
      31,
      "F1",
      8,
      PALETA.muted
    )
    dibujarTextoDerecha(
      ops,
      `Pagina ${numeroPagina} de ${totalEstimado}`,
      pageWidth - marginX,
      31,
      "F2",
      8,
      PALETA.muted
    )
    paginas.push(ops)
  }

  const asegurarEspacio = (necesario: number) => {
    if (y - necesario < bottomLimit) {
      cerrarPagina(paginas.length + 1, 1)
      abrirPagina(paginas.length + 1)
    }
  }

  abrirPagina(1)

  // 1. Hero strip con los 3 primeros datos clave (Trámite, Titular, CUIT)
  const destacados = datos.campos.slice(0, 3)
  const restoCampos = datos.campos.slice(3)

  if (destacados.length > 0) {
    const heroHeight = 52
    asegurarEspacio(heroHeight + 16)
    const heroBottom = y - heroHeight

    dibujarRect(
      ops,
      marginX,
      heroBottom,
      contentWidth,
      heroHeight,
      PALETA.surfaceAlt
    )
    dibujarRect(ops, marginX, heroBottom, 3, heroHeight, PALETA.accent)

    const slotW = contentWidth / destacados.length
    destacados.forEach((item, idx) => {
      const slotX = marginX + 14 + idx * slotW
      const maxCharsSlot = Math.max(16, Math.floor((slotW - 22) / 5.2))
      const lineasVal = envolverTexto(item.value || "-", maxCharsSlot)

      dibujarTexto(
        ops,
        item.label.toUpperCase(),
        slotX,
        y - 16,
        "F2",
        7,
        PALETA.accent
      )
      dibujarTexto(
        ops,
        lineasVal[0] ?? "-",
        slotX,
        y - 33,
        "F2",
        10.5,
        PALETA.ink
      )
    })

    y = heroBottom - 16
  }

  // 2. Alerta de faltantes (estilo moderno con barra lateral)
  if (datos.faltantes && datos.faltantes.length > 0) {
    const bulletLines: string[] = []
    for (const f of datos.faltantes) {
      const wrapped = envolverTexto(f, 78)
      wrapped.forEach((line, idx) => {
        bulletLines.push(idx === 0 ? `• ${line}` : `  ${line}`)
      })
    }

    const lineStep = 13.5
    const boxHeight = 28 + bulletLines.length * lineStep + 10
    asegurarEspacio(boxHeight + 14)

    const boxBottom = y - boxHeight
    dibujarRect(ops, marginX, boxBottom, contentWidth, boxHeight, PALETA.warnBg)
    dibujarRect(ops, marginX, boxBottom, 3, boxHeight, PALETA.warnBorder)

    let cursorY = y - 16
    dibujarTexto(
      ops,
      "Faltan datos para completar la simulacion",
      marginX + 14,
      cursorY,
      "F2",
      9.8,
      PALETA.warnInk
    )
    cursorY -= 16

    for (const bLine of bulletLines) {
      dibujarTexto(
        ops,
        bLine,
        marginX + 14,
        cursorY,
        "F1",
        9.2,
        PALETA.warnInk
      )
      cursorY -= lineStep
    }

    y = boxBottom - 16
  }

  // 3. Resto de campos en grilla moderna de 2 columnas
  const colGap = 14
  const colWidth = (contentWidth - colGap) / 2
  const innerPadX = 14
  const maxCharsCol = 42

  for (let i = 0; i < restoCampos.length; i += 2) {
    const izq = restoCampos[i]
    const der = restoCampos[i + 1]

    const izqLineas = envolverTexto(izq.value || "-", maxCharsCol)
    const derLineas = der ? envolverTexto(der.value || "-", maxCharsCol) : []

    const maxLineas = Math.max(izqLineas.length, derLineas.length, 1)
    const cardHeight = 26 + maxLineas * 13.5 + 10

    asegurarEspacio(cardHeight + 10)
    const rowBottom = y - cardHeight

    dibujarRect(
      ops,
      marginX,
      rowBottom,
      colWidth,
      cardHeight,
      PALETA.surface
    )
    dibujarRect(ops, marginX, rowBottom, 2, cardHeight, PALETA.hairline)

    dibujarTexto(
      ops,
      izq.label.toUpperCase(),
      marginX + innerPadX,
      y - 14,
      "F2",
      7.2,
      PALETA.muted
    )
    izqLineas.forEach((linea, idx) => {
      dibujarTexto(
        ops,
        linea,
        marginX + innerPadX,
        y - 28 - idx * 13.5,
        "F2",
        9.8,
        PALETA.ink
      )
    })

    if (der) {
      const rightX = marginX + colWidth + colGap
      dibujarRect(
        ops,
        rightX,
        rowBottom,
        colWidth,
        cardHeight,
        PALETA.surface
      )
      dibujarRect(ops, rightX, rowBottom, 2, cardHeight, PALETA.hairline)

      dibujarTexto(
        ops,
        der.label.toUpperCase(),
        rightX + innerPadX,
        y - 14,
        "F2",
        7.2,
        PALETA.muted
      )
      derLineas.forEach((linea, idx) => {
        dibujarTexto(
          ops,
          linea,
          rightX + innerPadX,
          y - 28 - idx * 13.5,
          "F2",
          9.8,
          PALETA.ink
        )
      })
    }

    y = rowBottom - 10
  }

  y -= 4

  // 4. Firmas verificadas
  const firmasLineas = envolverTexto(
    datos.firmasTexto ?? "Todavia no subiste documentos.",
    84
  )
  const firmasHeight = 26 + firmasLineas.length * 13 + 8
  asegurarEspacio(firmasHeight + 12)

  dibujarTexto(
    ops,
    "FIRMAS VERIFICADAS",
    marginX,
    y - 10,
    "F2",
    8,
    PALETA.muted
  )
  firmasLineas.forEach((linea, idx) => {
    dibujarTexto(
      ops,
      linea,
      marginX,
      y - 24 - idx * 13,
      "F1",
      9.5,
      PALETA.ink
    )
  })
  y -= firmasHeight + 10

  // 5. Aviso legal
  if (datos.avisoLegal) {
    const avisoLineas = envolverTexto(datos.avisoLegal, 82)
    const avisoHeight = 18 + avisoLineas.length * 12.5
    asegurarEspacio(avisoHeight + 8)

    const avisoBottom = y - avisoHeight
    dibujarRect(
      ops,
      marginX,
      avisoBottom,
      contentWidth,
      avisoHeight,
      PALETA.warnBg
    )
    dibujarRect(ops, marginX, avisoBottom, 2.5, avisoHeight, PALETA.warnBorder)

    avisoLineas.forEach((linea, idx) => {
      dibujarTexto(
        ops,
        linea,
        marginX + 12,
        y - 13 - idx * 12.5,
        idx === 0 ? "F2" : "F1",
        8.6,
        PALETA.warnInk
      )
    })

    y = avisoBottom - 10
  }

  cerrarPagina(paginas.length + 1, 1)

  // Numeración final "Pagina X de Y"
  const totalPaginas = paginas.length
  const paginasFinales = paginas.map((pageOps, idx) => {
    const num = idx + 1
    const actualizado = [...pageOps]
    const placeholder = `Pagina ${num} de 1`
    const finalLabel = `Pagina ${num} de ${totalPaginas}`
    const placeholderEscapado = `(${escaparTextoPdf(placeholder)}) Tj`
    const finalEscapado = `(${escaparTextoPdf(finalLabel)}) Tj`

    for (let i = actualizado.length - 1; i >= 0; i--) {
      if (actualizado[i] === placeholderEscapado) {
        const anchoFinal = estimarAnchoTexto(finalLabel, 8, true)
        const xDerecha = pageWidth - marginX - anchoFinal
        if (i >= 1 && actualizado[i - 1].endsWith("Tm")) {
          actualizado[i - 1] = `1 0 0 1 ${xDerecha.toFixed(2)} 31.00 Tm`
        }
        actualizado[i] = finalEscapado
        break
      }
    }
    return actualizado
  })

  // Construcción objetos PDF 1.4
  const objects: string[] = []
  const pageObjectIds: number[] = []
  let nextId = 5

  const pagePairs: Array<{ pageId: number; contentId: number; content: string }> = []

  for (const pageLines of paginasFinales) {
    const contentStream = pageLines.join("\n")
    const pageId = nextId++
    const contentId = nextId++
    pageObjectIds.push(pageId)
    pagePairs.push({ pageId, contentId, content: contentStream })
  }

  objects[1] = "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
  objects[2] = `2 0 obj\n<< /Type /Pages /Kids [${pageObjectIds
    .map((id) => `${id} 0 R`)
    .join(" ")}] /Count ${pageObjectIds.length} >>\nendobj\n`
  objects[3] =
    "3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
  objects[4] =
    "4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n"

  for (const pair of pagePairs) {
    objects[pair.contentId] = `${pair.contentId} 0 obj\n<< /Length ${pair.content.length} >>\nstream\n${pair.content}\nendstream\nendobj\n`
    objects[pair.pageId] = `${pair.pageId} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pageWidth.toFixed(2)} ${pageHeight.toFixed(2)}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${pair.contentId} 0 R >>\nendobj\n`
  }

  let pdf = "%PDF-1.4\n"
  const offsets: number[] = [0]

  for (let i = 1; i < objects.length; i++) {
    offsets[i] = pdf.length
    pdf += objects[i]
  }

  const xrefStart = pdf.length
  pdf += `xref\n0 ${objects.length}\n`
  pdf += "0000000000 65535 f \n"

  for (let i = 1; i < objects.length; i++) {
    const offsetStr = String(offsets[i]).padStart(10, "0")
    pdf += `${offsetStr} 00000 n \n`
  }

  pdf += `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\nstartxref\n${xrefStart}\n%%EOF`

  const blob = new Blob([pdf], { type: "application/pdf" })
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = nombreArchivo
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)

  window.setTimeout(() => {
    URL.revokeObjectURL(url)
  }, 1000)
}