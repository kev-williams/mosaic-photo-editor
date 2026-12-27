"use client";

import { Pipette } from "lucide-react";
import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Eyedropper } from "./eyedropper";

/** What a half-typed code would look like, for the swatch. Python decides whether it is valid. */
const preview = (hex: string) => {
  const v = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(hex.trim())?.[1];
  return v && `#${v.length === 3 ? [...v].map((c) => c + c).join("") : v}`.toLowerCase();
};

/** Colour picker, hex code, eyedropper and White. Typing counts at once, so the first click on Apply has it. */
export function ColorField({
  label,
  value,
  onChange,
  photoId,
  extensions,
}: {
  label: string;
  value: string;
  onChange: (hex: string) => void;
  photoId: string | undefined;
  extensions: string[];
}) {
  const id = useId();
  const [picking, setPicking] = useState(false);
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <div className="flex gap-2">
        <input
          type="color"
          aria-label={`${label}: colour picker`}
          value={preview(value) ?? "#ffffff"}
          onChange={(e) => onChange(e.target.value.toUpperCase())}
          className="border-input h-8 w-11 shrink-0 cursor-pointer rounded-md border bg-transparent p-1"
        />
        <Input id={id} value={value} maxLength={7} spellCheck={false} placeholder="#FFFFFF" onChange={(e) => onChange(e.target.value)} />
      </div>
      <div className="flex gap-2">
        <Button type="button" variant="outline" size="sm" className="flex-1" onClick={() => setPicking(true)}>
          <Pipette /> Eyedropper
        </Button>
        <Button type="button" variant="outline" size="sm" className="flex-1" onClick={() => onChange("#FFFFFF")}>
          White
        </Button>
      </div>
      {picking && (
        <Eyedropper
          {...{ photoId, extensions }}
          onClose={() => setPicking(false)}
          onPick={(hex) => {
            onChange(hex);
            setPicking(false);
          }}
        />
      )}
    </div>
  );
}
