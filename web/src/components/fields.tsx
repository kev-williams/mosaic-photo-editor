"use client";

import { ChevronDown } from "lucide-react";
import { useId, useState } from "react";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

export function Section({ title, open = true, children }: { title: string; open?: boolean; children: React.ReactNode }) {
  return (
    <Collapsible defaultOpen={open} className="border-b">
      <h2>
        <CollapsibleTrigger className="group flex h-10 w-full cursor-pointer items-center justify-between px-4 font-semibold -outline-offset-2">
          {title}
          <ChevronDown
            aria-hidden
            className="text-muted-foreground size-4 transition-transform group-data-[state=closed]:-rotate-90"
          />
        </CollapsibleTrigger>
      </h2>
      <CollapsibleContent className="space-y-4 px-4 pt-1 pb-5">{children}</CollapsibleContent>
    </Collapsible>
  );
}

export const Hint = ({ children }: { children: React.ReactNode }) => (
  <p className="text-muted-foreground text-xs leading-relaxed">{children}</p>
);

export function Toggle({ label, ...props }: { label: string } & React.ComponentProps<typeof Switch>) {
  const id = useId();
  return (
    <div className="flex min-h-6 items-center justify-between gap-3">
      <Label htmlFor={id} className="font-normal">
        {label}
      </Label>
      <Switch id={id} {...props} />
    </div>
  );
}

export function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { id: string; name: string }[];
  onChange: (v: T) => void;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={(v) => onChange(v as T)}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper">
          {options.map((o) => (
            <SelectItem key={o.id} value={o.id}>
              {o.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

/** Two or three choices side by side. */
export function Segments<T extends string>({
  label,
  value,
  options,
  onChange,
  disabled,
}: {
  label: string;
  value: T;
  options: { id: T; name: string; disabled?: boolean }[];
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  return (
    <div className="space-y-1.5">
      <p className="font-medium">{label}</p>
      <ToggleGroup
        type="single"
        aria-label={label}
        variant="outline"
        spacing={0}
        className="w-full"
        disabled={disabled}
        value={value}
        onValueChange={(v) => v && onChange(v as T)}
      >
        {options.map((o) => (
          <ToggleGroupItem key={o.id} value={o.id} disabled={o.disabled} className="flex-1">
            {o.name}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </div>
  );
}

export function Range({
  label,
  value,
  unit = "",
  onChange,
  ...props
}: { label: string; value: number; unit?: string; onChange: (v: number) => void } & Omit<
  React.ComponentProps<typeof Slider>,
  "value" | "onChange"
>) {
  return (
    <div className="space-y-3">
      <div className="flex justify-between gap-3">
        <span className="font-medium">{label}</span>
        <span className="shrink-0 tabular-nums">{props.disabled ? "Not used" : `${value}${unit}`}</span>
      </div>
      <Slider aria-label={label} aria-valuetext={`${value}${unit}`} value={[value]} onValueChange={([v]) => v !== undefined && onChange(v)} {...props} />
    </div>
  );
}

/** A whole number. What is typed counts only while it is allowed; until then the form can't be applied. */
export function NumberField({
  label,
  value,
  min,
  max,
  onChange,
  disabled,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (v: number) => void;
  disabled?: boolean;
}) {
  const id = useId();
  const [typed, setTyped] = useState<string | null>(null);
  const fine = (raw: string) => /^\d+$/.test(raw) && +raw >= min && +raw <= max;
  const wrong = typed !== null && !fine(typed);
  return (
    <div className="min-w-0 flex-1 space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        type="number"
        required
        {...{ min, max, disabled }}
        value={typed ?? value}
        aria-invalid={wrong || undefined}
        aria-describedby={wrong ? `${id}-wrong` : undefined}
        onChange={(e) => {
          setTyped(e.target.value);
          if (fine(e.target.value)) onChange(+e.target.value);
        }}
        onBlur={() => !wrong && setTyped(null)}
      />
      {wrong && (
        <p id={`${id}-wrong`} role="alert" className="text-destructive text-xs font-medium">
          Use a whole number from {min} to {max}.
        </p>
      )}
    </div>
  );
}
