"use client"

import React, { useRef, useState } from "react"
import { Boton } from "../../../components/Boton"

export interface DocumentoAdjunto {
  id: string
  nombre: string
  tamanoKb: number
  tipo: string
}

interface SubirDocumentosSimulacionProps {
  documentos: DocumentoAdjunto[]
  onChangeDocumentos: (docs: DocumentoAdjunto[]) => void
  onAtras?: () => void
  onContinuarAlResumen?: () => void
}

const TAMANO_MAX_MB = 10

export function SubirDocumentosSimulacion({
  documentos,
  onChangeDocumentos,
  onAtras,
  onContinuarAlResumen,
}: SubirDocumentosSimulacionProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [errorArchivo, setErrorArchivo] = useState<string | null>(null)

  const procesarArchivos = (lista: FileList | null) => {
    if (!lista || lista.length === 0) return
    setErrorArchivo(null)

    const nuevos: DocumentoAdjunto[] = []
    for (const file of Array.from(lista)) {
      const tamanoKb = Math.max(1, Math.round(file.size / 1024))
      if (file.size > TAMANO_MAX_MB * 1024 * 1024) {
        setErrorArchivo(`"${file.name}" supera el límite de ${TAMANO_MAX_MB} MB.`)
        continue
      }
      nuevos.push({
        id: `${file.name}-${file.lastModified}-${Math.random().toString(36).slice(2, 7)}`,
        nombre: file.name,
        tamanoKb,
        tipo: file.type || "archivo",
      })
    }

    if (nuevos.length > 0) {
      onChangeDocumentos([...documentos, ...nuevos])
    }
  }

  const eliminarDocumento = (id: string) => {
    onChangeDocumentos(documentos.filter((doc) => doc.id !== id))
  }

  return (
    <section
      aria-labelledby="titulo-paso-documentos"
      className="w-full rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-7"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="type-label-eyebrow uppercase tracking-[0.12em] text-[#3B5BDB]">
            DOCUMENTACIÓN PREVIA AL RESUMEN
          </p>
          <h2 id="titulo-paso-documentos" className="mt-1 type-heading-card text-[#0F172A]">
            Añadir documentos del caso
          </h2>
          <p className="mt-1 type-body-secondary text-slate-600">
            Subí los comprobantes o planos que tengas a mano. Podés continuar al resumen y revisarlos todos juntos.
          </p>
        </div>
      </div>

      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault()
          procesarArchivos(e.dataTransfer.files)
        }}
        className="mt-5 flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-7 text-center"
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg,.webp"
          className="hidden"
          onChange={(e) => {
            procesarArchivos(e.target.files)
            e.target.value = ""
          }}
        />

        <p className="type-body-primary font-semibold text-slate-800">
          Arrastrá tus archivos acá o elegilos desde tu dispositivo
        </p>
        <p className="mt-1 type-body-caption text-slate-500">
          PDF, JPG, PNG o WEBP · Hasta {TAMANO_MAX_MB} MB por archivo
        </p>

        <div className="mt-4">
          <Boton
            type="button"
            variante="secundario"
            tamanio="compacto"
            onClick={() => inputRef.current?.click()}
          >
            Seleccionar archivos
          </Boton>
        </div>
      </div>

      {errorArchivo && (
        <p role="alert" className="mt-3 type-body-caption text-red-700">
          {errorArchivo}
        </p>
      )}

      {documentos.length > 0 && (
        <ul className="mt-4 flex flex-col gap-2">
          {documentos.map((doc) => (
            <li
              key={doc.id}
              className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5"
            >
              <div className="min-w-0">
                <p className="truncate type-body-primary font-medium text-slate-900">
                  {doc.nombre}
                </p>
                <p className="type-body-caption text-slate-500">
                  {doc.tamanoKb} KB
                </p>
              </div>

              <Boton
                type="button"
                variante="secundario"
                tamanio="compacto"
                onClick={() => eliminarDocumento(doc.id)}
              >
                Quitar
              </Boton>
            </li>
          ))}
        </ul>
      )}

      {(onAtras || onContinuarAlResumen) && (
        <div className="mt-6 flex items-center justify-between gap-3 border-t border-slate-100 pt-4">
          {onAtras ? (
            <Boton type="button" variante="secundario"  onClick={onAtras}>
              ← Anterior
            </Boton>
          ) : (
            <span />
          )}

          {onContinuarAlResumen && (
            <Boton type="button" variante="primario" onClick={onContinuarAlResumen}>
              Ir al resumen →
            </Boton>
          )}
        </div>
      )}
    </section>
  )
}