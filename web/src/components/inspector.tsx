"use client";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ok, type Bootstrap, type Draft, type Schemas } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import { sameDraft } from "@/lib/draft";
import { ColorField } from "./color-field";
import { Choice, Hint, NumberField, Range, Section, Segments, Toggle } from "./fields";

type Change = (change: Partial<Draft>) => void;
type Full = { [K in keyof Draft]-?: Exclude<Draft[K], undefined> };
type Part = { draft: Full; set: Change; boot: Bootstrap; means: Schemas["Resolved"] | undefined };

function Output({ draft, set, boot, means, setFormat }: Part & { setFormat: (fmt: Full["fmt"]) => void }) {
  const on = means?.enabled;
  const format = boot.formats.find((f) => f.id === draft.fmt);
  return (
    <Section title="Output">
      <div className="space-y-1.5">
        <Choice
          label="Format"
          value={draft.fmt}
          options={boot.formats.map((f) => ({ id: f.id, name: f.label }))}
          onChange={setFormat}
        />
        {format && <Hint>{format.help}</Hint>}
      </div>
      <Range
        label="Quality"
        min={1}
        max={100}
        disabled={on?.quality === false}
        value={draft.quality}
        onChange={(quality) => set({ quality })}
      />
      <Toggle
        label="Lossless WebP"
        disabled={on?.lossless === false}
        checked={draft.lossless}
        onCheckedChange={(lossless) => set({ lossless })}
      />
      <Toggle
        label="Light sharpening after resizing"
        checked={draft.sharpen}
        onCheckedChange={(sharpen) => set({ sharpen })}
      />
      <div className="space-y-1">
        <Toggle label="Keep EXIF metadata" checked={draft.keep_meta} onCheckedChange={(keep_meta) => set({ keep_meta })} />
        <Hint>Off removes camera and GPS data.</Hint>
      </div>
    </Section>
  );
}

function CustomSize({ draft, set }: Part) {
  const id = useId();
  const size = draft.custom_size;
  const change = (part: { width?: number; height?: number; max_width?: number }) =>
    set({ custom_size: { ...size, ...part } as Full["custom_size"] });
  return (
    <>
      <Segments
        label="Size by"
        value={size.by ?? "ratio"}
        options={[
          { id: "ratio", name: "Aspect ratio" },
          { id: "pixels", name: "Exact size" },
        ]}
        onChange={(by) =>
          set({
            custom_size:
              by === "ratio" ? { by, width: 4, height: 5, max_width: 1200 } : { by, width: 1200, height: 1500 },
          })
        }
      />
      {size.by === "pixels" ? (
        <div key="pixels" className="flex gap-3">
          <NumberField label="Width (px)" min={16} max={10000} value={size.width} onChange={(width) => change({ width })} />
          <NumberField label="Height (px)" min={16} max={10000} value={size.height} onChange={(height) => change({ height })} />
        </div>
      ) : (
        <div key="ratio" className="space-y-4">
          <div className="flex gap-3">
            <NumberField label="Ratio width" min={1} max={100} value={size.width} onChange={(width) => change({ width })} />
            <NumberField label="Ratio height" min={1} max={100} value={size.height} onChange={(height) => change({ height })} />
          </div>
          <NumberField label="Max width (px)" min={16} max={10000} value={size.max_width} onChange={(max_width) => change({ max_width })} />
        </div>
      )}
      <div className="space-y-1.5">
        <Label htmlFor={id}>Label for file names</Label>
        <Input id={id} maxLength={60} value={draft.custom_label} onChange={(e) => set({ custom_label: e.target.value })} />
      </div>
    </>
  );
}

function Crop(part: Part) {
  const { draft, set, boot, means } = part;
  const on = means?.enabled;
  const shapes = boot.presets.map((p) => ({ id: p.slug, name: p.name }));
  return (
    <Section title="Crop">
      <Choice
        label="Shape"
        value={draft.shape}
        options={shapes}
        onChange={(shape) => set({ shape, cap_kb: null, head_size: null })}
      />
      {draft.shape === "full" && (
        <NumberField
          label="Longest side (px)"
          min={16}
          max={10000}
          value={draft.longest_side}
          onChange={(longest_side) => set({ longest_side })}
        />
      )}
      {draft.shape === "custom" && <CustomSize {...part} />}
      {means && <Hint>{means.size_caption}</Hint>}
      {on?.crop !== false && (
        <Segments
          label="Position"
          value={draft.anchor}
          options={[
            { id: "face", name: "Face", disabled: !boot.face_detection },
            { id: "top", name: "Top" },
            { id: "center", name: "Centre" },
          ]}
          onChange={(anchor) => set({ anchor })}
        />
      )}
      <div className="space-y-1.5">
        <NumberField
          key={draft.shape}
          label="Size cap (KB)"
          min={0}
          max={20000}
          disabled={on?.cap === false}
          value={draft.cap_kb ?? means?.recommended_cap_kb ?? 0}
          onChange={(cap_kb) => set({ cap_kb })}
        />
        <Hint>
          {on?.cap === false
            ? "Not used for PNG, GIF or lossless WebP: they have no quality to lower."
            : "0 = no cap. Quality is lowered until the file fits, never below 40."}
        </Hint>
        <details className="text-xs">
          <summary className="text-muted-foreground hover:text-foreground w-fit cursor-pointer">Recommended size caps</summary>
          <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1">
            {boot.cap_advice.map((a) => (
              <div key={a.use} className="contents">
                <dt>{a.use}</dt>
                <dd className="text-right tabular-nums">{a.cap}</dd>
              </div>
            ))}
          </dl>
        </details>
      </div>
    </Section>
  );
}

function Names({ draft, set, means }: Part) {
  const id = useId();
  return (
    <Section title="File names" open={false}>
      <Toggle label="Clean names" checked={draft.clean_names} onCheckedChange={(clean_names) => set({ clean_names })} />
      <Toggle
        label={`Add "-${means?.shape_slug ?? draft.shape}" to the name`}
        checked={draft.add_variant}
        onCheckedChange={(add_variant) => set({ add_variant })}
      />
      <Toggle label="Add dimensions" checked={draft.add_dims} onCheckedChange={(add_dims) => set({ add_dims })} />
      <div className="space-y-1.5">
        <Label htmlFor={id}>Prefix (optional)</Label>
        <Input
          id={id}
          maxLength={100}
          placeholder="e.g. faculty"
          value={draft.prefix}
          onChange={(e) => set({ prefix: e.target.value })}
        />
      </div>
    </Section>
  );
}

function Head({ draft, set, means }: Part) {
  const on = means?.enabled;
  const sized = draft.head_size ?? means?.head_size ?? false;
  return (
    <Section title="Head and face" open={false}>
      {on?.crop === false ? (
        <Hint>Not used when Shape is None (no cropping).</Hint>
      ) : on?.head === false ? (
        <Hint>Choose Face under Position to size and place heads consistently.</Hint>
      ) : (
        <>
          <Toggle label="Consistent head size" checked={sized} onCheckedChange={(head_size) => set({ head_size })} />
          {sized ? (
            <>
              <Range
                label="Face height"
                unit="%"
                min={25}
                max={55}
                value={draft.head_percent}
                onChange={(head_percent) => set({ head_percent })}
              />
              <Hint>
                Zooms in on wide shots so every face fills the same share of the frame. 38% matches a typical
                professional headshot; higher is tighter.
              </Hint>
            </>
          ) : (
            <Hint>Faces are centred but keep the size they have in the photo.</Hint>
          )}
        </>
      )}
    </Section>
  );
}

type Picking = { photoId: string | undefined; extensions: string[] };

function Background({ draft, set, boot, picking }: Part & { picking: Picking }) {
  const { ai } = useApp();
  const [asking, setAsking] = useState(false);
  if (draft.shape !== "profile")
    return (
      <Section title="Background" open={false}>
        <Hint>Only for the Profile headshot shape.</Hint>
      </Section>
    );
  return (
    <Section title="Background" open={false}>
      <Toggle
        label="Replace background (AI)"
        disabled={!boot.ai_available}
        checked={draft.replace_background}
        onCheckedChange={(want) => (want ? setAsking(true) : set({ replace_background: false, background_consent: false }))}
      />
      {!boot.ai_available && <Hint>{boot.ai_hint}</Hint>}
      {draft.replace_background && (
        <>
          <ColorField
            label="Background colour"
            value={draft.background_color}
            onChange={(background_color) => set({ background_color })}
            {...picking}
          />
          <Toggle
            label="Add headroom to tight photos"
            checked={draft.background_headroom}
            onCheckedChange={(background_headroom) => set({ background_headroom })}
          />
          <Hint>Adds background colour above photos with too little space over the head, up to 25% of the photo height.</Hint>
          {ai === "loading" && <Hint>The AI models are still loading. The first photo takes a little longer.</Hint>}
        </>
      )}
      <Dialog open={asking} onOpenChange={setAsking}>
        <DialogContent>
          <DialogTitle>Replace the background?</DialogTitle>
          <DialogDescription>
            Mosaic will use AI to replace the background of profile crops with a plain colour: white, unless you choose
            another. It runs on this computer. Check the hair edges in the result.
          </DialogDescription>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setAsking(false)}>
              No
            </Button>
            <Button
              type="button"
              onClick={() => {
                set({ replace_background: true, background_consent: true });
                setAsking(false);
              }}
            >
              Yes, replace it
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Section>
  );
}

function Extend({ draft, set, boot, means, picking }: Part & { picking: Picking }) {
  const { top = 50, side: beside = 50, bottom = 50 } = means?.extend_limits ?? {};
  const portrait = draft.shape === "profile";
  const plain = draft.extend_fill === "plain";
  if (draft.shape === "full")
    return (
      <Section title="Extend canvas" open={false}>
        <Hint>Not used when Shape is None (no cropping).</Hint>
      </Section>
    );
  const side = (key: "extend_top" | "extend_side" | "extend_bottom", label: string, max: number, step: number) => (
    <Range label={label} unit="%" min={0} max={max} step={step} value={Math.min(draft[key], max)} onChange={(v) => set({ [key]: v })} />
  );
  return (
    <Section title="Extend canvas" open={false}>
      <div className="space-y-1">
        <Toggle
          label="Extend canvas"
          checked={draft.extend}
          onCheckedChange={(extend) => set({ extend, ...(!boot.ai_available && { extend_fill: "plain" as const }) })}
        />
        <Hint>Lets crops reach beyond the photo&apos;s edges.</Hint>
      </div>
      {draft.extend && (
        <>
          <Segments
            label="Fill new areas with"
            value={draft.extend_fill}
            options={[
              { id: "plain", name: "Plain colour" },
              { id: "ai", name: "AI generated", disabled: !boot.ai_available },
            ]}
            onChange={(extend_fill) => set({ extend_fill })}
          />
          {!boot.ai_available && <Hint>{boot.ai_hint}</Hint>}
          {plain && (
            <ColorField label="Fill colour" value={draft.extend_color} onChange={(extend_color) => set({ extend_color })} {...picking} />
          )}
          {side("extend_top", "Most above", top, 5)}
          {side("extend_side", "Most on each side", beside, 1)}
          {side("extend_bottom", "Most below", bottom, portrait ? 1 : 5)}
          <Hint>
            {draft.replace_background && portrait
              ? "The background is being replaced, so new areas use the background colour."
              : plain
                ? "Best for studio or graphic backdrops."
                : portrait
                  ? "Above and beside, matching backdrop is generated. Below, the clothing is lengthened without inventing anything."
                  : "New areas match the photo's backdrop. Leave Most below at 0 for photos of people."}
          </Hint>
        </>
      )}
    </Section>
  );
}

/** The settings. Format counts at once; everything else waits for Apply. */
export function Inspector({
  boot,
  applied,
  onApply,
  photoId,
  convert,
}: {
  boot: Bootstrap;
  applied: Draft;
  onApply: (draft: Draft) => void;
  photoId: string | undefined;
  /** Batch only. What was changed but not applied counts too. */
  convert?: { label: string; disabled: boolean; start: (draft: Draft) => void };
}) {
  const [draft, setDraft] = useState(applied as Full); // the defaults from Python have every field
  const set: Change = (change) => setDraft((d) => ({ ...d, ...change }));
  const changed = !sameDraft(draft, applied);

  // Python says what a draft means: captions, which settings count, and what isn't valid.
  const resolved = useQuery({
    queryKey: ["resolve", draft],
    queryFn: () => ok<Schemas["Resolved"]>(api.POST("/api/settings/resolve", { body: draft })),
    placeholderData: (old) => old,
  });
  const invalid = resolved.error?.message;
  const part: Part = { draft, set, boot, means: resolved.data };
  const picking = { photoId, extensions: boot.input_extensions };

  return (
    <aside aria-label="Settings" className="bg-card flex w-80 shrink-0 flex-col border-l">
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(e) => {
          e.preventDefault();
          if (invalid) return;
          const by = (e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
          if (by?.value === "convert") convert?.start(draft);
          else if (changed) onApply(draft);
        }}
      >
        <div className="min-h-0 flex-1 scroll-pb-4 overflow-y-auto">
          <Output
            {...part}
            setFormat={(fmt) => {
              set({ fmt });
              onApply({ ...applied, fmt });
            }}
          />
          <Crop {...part} />
          <Names {...part} />
          <Head {...part} />
          <Background {...part} picking={picking} />
          <Extend {...part} picking={picking} />
        </div>

        <div className="space-y-2 border-t p-4">
          {invalid && (
            <p role="alert" className="text-destructive text-xs font-medium">
              {invalid}
            </p>
          )}
          <Button
            type="submit"
            size="lg"
            className="w-full"
            variant={changed && !convert ? "default" : convert ? "outline" : "secondary"}
            disabled={!changed}
          >
            {changed ? "Apply changes" : "Settings applied"}
          </Button>
          {convert && (
            <Button type="submit" value="convert" size="lg" className="w-full" disabled={convert.disabled}>
              {convert.label}
            </Button>
          )}
        </div>
      </form>
    </aside>
  );
}
