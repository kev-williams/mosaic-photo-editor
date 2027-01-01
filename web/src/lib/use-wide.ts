import { useSyncExternalStore } from "react";

const query = () => window.matchMedia("(min-width: 1280px)");

/** Whether crop and result fit side by side. */
export const useWide = () =>
  useSyncExternalStore(
    (changed) => {
      const q = query();
      q.addEventListener("change", changed);
      return () => q.removeEventListener("change", changed);
    },
    () => query().matches,
    () => true,
  );
