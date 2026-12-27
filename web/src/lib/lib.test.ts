import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Draft } from "./api";
import { sameDraft } from "./draft";
import { listen } from "./events";
import { boxStyle, fileSize, pixels } from "./format";
import { readToken } from "./token";

describe("token", () => {
  beforeEach(() => sessionStorage.clear());

  it("comes from the address once, is taken out of it, and survives a reload", () => {
    history.replaceState(null, "", "/batch?folder=x#token=abc");
    expect(readToken()).toBe("abc");
    expect(location.pathname + location.search + location.hash).toBe("/batch?folder=x");
    expect(readToken()).toBe("abc");
  });

  it("is empty when nothing gave one", () => expect(readToken()).toBe(""));

  it("can be in the page, as in Docker", () => {
    document.head.innerHTML = '<meta name="mosaic-token" content="from-page">';
    expect(readToken()).toBe("from-page");
    document.head.innerHTML = "";
  });
});

describe("format", () => {
  it("writes sizes", () => {
    expect([12, 2048, 3 * 1024 * 1024].map(fileSize)).toEqual(["12 B", "2.0 KB", "3.0 MB"]);
    expect(pixels([800, 1200])).toBe("800 × 1200 px");
    expect(pixels(null)).toBe("");
  });

  it("places a crop on a photo of any size, also beyond its edge", () => {
    expect(boxStyle([100, -50, 300, 250], [400, 500])).toEqual({ left: "25%", top: "-10%", width: "50%", height: "60%" });
  });
});

it("compares settings whatever their order", () => {
  const a = { fmt: "webp", quality: 82, custom_size: { by: "ratio", width: 4, height: 5 } } as Draft;
  const b = { custom_size: { height: 5, width: 4, by: "ratio" }, quality: 82, fmt: "webp" } as Draft;
  expect(sameDraft(a, b)).toBe(true);
  expect(sameDraft(a, { ...b, custom_size: { by: "ratio", width: 3, height: 5, max_width: 1200 } })).toBe(false);
});

describe("events", () => {
  class FakeSource extends EventTarget {
    static last: FakeSource;
    onerror: (() => void) | null = null;
    close = vi.fn();
    constructor(readonly url: string) {
      super();
      FakeSource.last = this;
    }
  }
  beforeEach(() => vi.stubGlobal("EventSource", FakeSource));
  afterEach(() => vi.unstubAllGlobals());

  it("passes on data, says when the connection is lost, and closes", () => {
    const ai = vi.fn();
    const lost = vi.fn();
    const stop = listen("/api/events?sig=1", { ai }, lost);
    FakeSource.last.dispatchEvent(new MessageEvent("ai", { data: '{"state":"ready"}' }));
    expect(ai).toHaveBeenCalledWith({ state: "ready" });
    FakeSource.last.onerror?.();
    expect(lost).toHaveBeenCalledOnce();
    stop();
    expect(FakeSource.last.close).toHaveBeenCalledOnce();
  });
});
