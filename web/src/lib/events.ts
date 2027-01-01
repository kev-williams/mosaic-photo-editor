import type { Rendered, Schemas, Tile } from "./api";

export type AiState = "idle" | "loading" | "ready" | "failed";

export type ServerEvents = {
  hello: Record<string, never>;
  resync: Record<string, never>;
  ai: { state: AiState };
  job: Schemas["JobView"];
  update: Schemas["UpdateView"];
  result: { job_id: string; item: Rendered };
  preview: { job_id: string; item: Tile };
  photo_error: { job_id: string; id: string; message: string };
};

export type Handlers = { [K in keyof ServerEvents]?: (data: ServerEvents[K]) => void };

/** Listens to the app's one event stream. The browser reconnects by itself and asks for what it missed. */
export function listen(url: string, on: Handlers, onLost: () => void): () => void {
  const source = new EventSource(url);
  for (const [name, handler] of Object.entries(on)) {
    source.addEventListener(name, (e) => (handler as (d: unknown) => void)(JSON.parse((e as MessageEvent).data)));
  }
  source.onerror = onLost;
  return () => source.close();
}
