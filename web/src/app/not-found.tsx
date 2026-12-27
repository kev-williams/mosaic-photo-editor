import Link from "next/link";
import { FileQuestion } from "lucide-react";
import { Notice } from "@/components/notice";

export default function NotFound() {
  return (
    <main className="grid min-h-0 flex-1 place-items-center bg-canvas">
      <Notice icon={<FileQuestion />} title="There is nothing at this address">
        <Link className="underline underline-offset-4" href="/">
          Go to Upload
        </Link>
      </Notice>
    </main>
  );
}
