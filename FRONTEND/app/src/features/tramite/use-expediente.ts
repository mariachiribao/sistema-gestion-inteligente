"use client"

import { useCallback, useEffect, useState } from "react"
import type { ActionResult, BackendError } from "../caso/contract"
import {
  actualizarExpediente,
  cerrarExpediente,
  crearExpediente,
  obtenerExpediente,
  presentarExpediente,
  quitarDocumento,
  subirDocumento,
} from "./actions"
import type { Expediente, ExpedienteUpdate } from "./types"

// Token del expediente: por pestaña (sessionStorage), nunca en localStorage ni en la URL.
const tokenKey = (conversationId: string) => `tadia_case_token_${conversationId}`

function leerToken(conversationId: string | null): string | null {
  if (!conversationId || typeof window === "undefined") return null
  try {
    return window.sessionStorage.getItem(tokenKey(conversationId))
  } catch {
    return null
  }
}

function guardarToken(conversationId: string, token: string | null) {
  try {
    if (token) window.sessionStorage.setItem(tokenKey(conversationId), token)
    else window.sessionStorage.removeItem(tokenKey(conversationId))
  } catch {
    // Sin storage el expediente se pierde al recargar; la página sigue funcionando.
  }
}

export function useExpediente(conversationId: string | null) {
  const [expediente, setExpediente] = useState<Expediente | null>(null)
  const [token, setToken] = useState<string | null>(null)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<BackendError | null>(null)

  const aplicar = useCallback(
    (res: ActionResult<Expediente>) => {
      if (!res.ok) {
        setError(res.error)
        // Expediente vencido o inexistente: se olvida el token y se puede iniciar otro.
        if (conversationId && [403, 404, 410].includes(res.error.status)) {
          guardarToken(conversationId, null)
          setToken(null)
          setExpediente(null)
        }
        return false
      }
      setError(null)
      setExpediente(res.data)
      return true
    },
    [conversationId]
  )

  useEffect(() => {
    const guardado = leerToken(conversationId)
    if (!conversationId || !guardado) return
    let activo = true
    void Promise.resolve().then(async () => {
      setToken(guardado)
      setCargando(true)
      const res = await obtenerExpediente(conversationId, guardado)
      if (activo) {
        aplicar(res)
        setCargando(false)
      }
    })
    return () => {
      activo = false
    }
  }, [conversationId, aplicar])

  async function correr(fn: (cid: string, tok: string) => Promise<ActionResult<Expediente>>) {
    if (!conversationId || !token) return false
    setCargando(true)
    try {
      return aplicar(await fn(conversationId, token))
    } finally {
      setCargando(false)
    }
  }

  return {
    expediente,
    token,
    cargando,
    error,
    limpiarError: () => setError(null),
    async iniciar() {
      if (!conversationId) return false
      setCargando(true)
      try {
        const res = await crearExpediente(conversationId)
        if (res.ok && res.data.token) {
          guardarToken(conversationId, res.data.token)
          setToken(res.data.token)
        }
        return aplicar(res)
      } finally {
        setCargando(false)
      }
    },
    actualizar: (cambios: ExpedienteUpdate) => correr((cid, tok) => actualizarExpediente(cid, tok, cambios)),
    subir: async (slot: string, archivo: File) => {
      if (archivo.size > 4 * 1024 * 1024) {
        setError({ code: "FILE_TOO_LARGE", message: "El archivo supera los 4 MB. Usá los documentos del kit de muestra.", status: 413 })
        return false
      }
      const bytes = new Uint8Array(await archivo.arrayBuffer())
      let binario = ""
      for (let i = 0; i < bytes.length; i += 0x8000) binario += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
      const base64 = btoa(binario)
      return correr((cid, tok) => subirDocumento(cid, tok, { slot, nombre: archivo.name, tipo: archivo.type, base64 }))
    },
    quitar: (slot: string) => correr((cid, tok) => quitarDocumento(cid, tok, slot)),
    presentar: () => correr((cid, tok) => presentarExpediente(cid, tok)),
    async cerrar() {
      if (!conversationId || !token) return
      setCargando(true)
      const res = await cerrarExpediente(conversationId, token)
      setCargando(false)
      if (res.ok) {
        guardarToken(conversationId, null)
        setToken(null)
        setExpediente(null)
      } else {
        setError(res.error)
      }
    },
  }
}
