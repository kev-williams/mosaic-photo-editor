import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";

const KEYS = [
  ["Drag inside the frame", "Move the crop"],
  ["Drag a corner or edge", "Resize it, keeping its shape"],
  ["Hold Option while dragging", "Don't snap to the centre and edges"],
  ["Esc while dragging", "Put it back"],
  ["Arrow keys", "Move a little; with Shift, more"],
  ["+ and -", "Zoom in and out"],
  ["Pinch, or Cmd + scroll", "Zoom at the pointer"],
  ["Page Up, Page Down", "Previous or next photo"],
];

export function Shortcuts(props: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog {...props}>
      <DialogContent>
        <DialogTitle>Shortcuts</DialogTitle>
        <DialogDescription>Click the crop frame first to use the keys on it.</DialogDescription>
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
          {KEYS.map(([keys, what]) => (
            <div key={keys} className="contents">
              <dt className="font-medium">{keys}</dt>
              <dd className="text-muted-foreground">{what}</dd>
            </div>
          ))}
        </dl>
      </DialogContent>
    </Dialog>
  );
}
