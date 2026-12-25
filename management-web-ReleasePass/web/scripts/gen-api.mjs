import console from 'node:console'
import { URL } from 'node:url'
import { existsSync } from 'node:fs'
import { mkdir, writeFile } from 'node:fs/promises'
import openapiTS, { astToString } from 'openapi-typescript'

const schema = new URL('../../contracts/backend.openapi.json', import.meta.url)
const destination = new URL('../src/types/generated/', import.meta.url)

if (!existsSync(schema)) {
  console.info('OpenAPI chÆ°a cÃ³ táº¡i contracts/backend.openapi.json. Bá» qua sinh type.')
} else {
  const types = await openapiTS(schema)
  await mkdir(destination, { recursive: true })
  await writeFile(new URL('api.ts', destination), astToString(types))
  console.info('ÄÃ£ sinh src/types/generated/api.ts.')
}
