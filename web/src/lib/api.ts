import createClient, { type Middleware } from "openapi-fetch";
import type { Readable } from "openapi-typescript-helpers";
import type { components, paths } from "./api-types";
import { readToken } from "./token";

export type Schemas = components["schemas"];
export type Draft = Schemas["Draft"];
export type Bootstrap = Schemas["Bootstrap"];
export type Item = Schemas["ItemView"];
export type Editor = Schemas["Editor"];
export type Rendered = Schemas["Rendered"];
export type Tile = Schemas["Tile"];
export type Step = Schemas["CropStep"]["action"];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly field: string | null = null,
  ) {
    super(message);
  }
}

let token: string | undefined;

const auth: Middleware = {
  onRequest({ request }) {
    token ??= readToken();
    request.headers.set("X-Mosaic-Token", token);
    return request;
  },
  onError() {
    return new ApiError(0, "offline", "The photo engine isn't answering.");
  },
};

export const api = createClient<paths>({ baseUrl: typeof location === "undefined" ? "" : location.origin });
api.use(auth);

/** The data of a call, or an ApiError with the message Python gave. Name the schema you expect: the client
 *  widens tuples like [width, height] to number[], and this checks the name against the endpoint. */
export async function ok<T>(call: Promise<{ data?: Readable<T>; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok) return data as T;
  const e = (error ?? {}) as Partial<Schemas["Problem"]>;
  throw new ApiError(response.status, e.code ?? "error", e.message ?? "Something went wrong.", e.field ?? null);
}

export function uploadFiles(files: File[]) {
  return ok<Schemas["Added"]>(
    api.POST("/api/items/upload", {
      body: { files: files as unknown as string[] }, // the schema calls a file a string
      bodySerializer: () => {
        const form = new FormData();
        for (const f of files) form.append("files", f, f.name);
        return form;
      },
    }),
  );
}
