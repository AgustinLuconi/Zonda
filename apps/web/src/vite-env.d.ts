/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string
  /** "true" solo en la compilación de las pruebas con navegador. */
  readonly VITE_E2E?: string
}
