/** Files from a drop. A folder gives the photos directly inside it, like Browse does. */
export async function droppedFiles(data: DataTransfer, extensions: string[]): Promise<File[]> {
  // the list is emptied as soon as the drop is handled, so everything is taken from it first
  const entries = [...data.items].filter((i) => i.kind === "file").map((i) => i.webkitGetAsEntry?.() ?? i.getAsFile());
  const isPhoto = (f: File) => !f.name.startsWith(".") && extensions.some((e) => f.name.toLowerCase().endsWith(e));
  const found = await Promise.all(
    entries.map(async (e) => {
      if (!e) return [];
      if (e instanceof File) return [e];
      if (e.isFile) return [await file(e as FileSystemFileEntry)];
      const inFolder = (await list(e as FileSystemDirectoryEntry)).filter((x) => x.isFile) as FileSystemFileEntry[];
      return (await Promise.all(inFolder.map(file))).filter(isPhoto).sort((a, b) => a.name.localeCompare(b.name));
    }),
  );
  return found.flat();
}

const file = (entry: FileSystemFileEntry) => new Promise<File>((done, fail) => entry.file(done, fail));

async function list(folder: FileSystemDirectoryEntry): Promise<FileSystemEntry[]> {
  const reader = folder.createReader();
  const all: FileSystemEntry[] = [];
  for (;;) {
    const some = await new Promise<FileSystemEntry[]>((done, fail) => reader.readEntries(done, fail)); // 100 at a time
    if (!some.length) return all;
    all.push(...some);
  }
}
