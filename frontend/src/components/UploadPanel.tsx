import { useRef, useState } from "react";
import { FileUp, Loader2, Play, Sparkles } from "lucide-react";
import type { SampleInfo } from "../types";

interface UploadPanelProps {
  samples: SampleInfo[];
  isProcessing: boolean;
  onUploadFile: (file: File) => Promise<void>;
  onRunSample: (filename: string) => Promise<void>;
}

export function UploadPanel({
  samples,
  isProcessing,
  onUploadFile,
  onRunSample,
}: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = async (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    await onUploadFile(file);
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-col gap-5 lg:flex-row lg:items-stretch">
        {/* Dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            void handleFiles(e.dataTransfer.files);
          }}
          onClick={() => inputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              inputRef.current?.click();
            }
          }}
          className={`flex flex-1 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition ${
            isDragging
              ? "border-indigo-500 bg-indigo-50/70"
              : "border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30"
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            onChange={(e) => {
              void handleFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            {isProcessing ? (
              <Loader2 className="h-6 w-6 animate-spin" />
            ) : (
              <FileUp className="h-6 w-6" />
            )}
          </div>
          <p className="text-sm font-semibold text-slate-900">
            {isProcessing ? "Running LangGraph Invoice Agent..." : "Drop a PDF invoice or click to upload"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Extracts vendor, invoice #, dates, tax & line items, checks PO records via SQL + ChromaDB RAG
          </p>
        </div>

        {/* Sample quick-run */}
        <div className="flex-1 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <div className="mb-3 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-indigo-600" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
              1-Click Sample PDF Scenarios
            </h3>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {samples.map((sample) => (
              <button
                key={sample.filename}
                type="button"
                disabled={isProcessing}
                onClick={() => void onRunSample(sample.filename)}
                className="group flex flex-col items-start rounded-lg border border-slate-200 bg-white p-2.5 text-left transition hover:border-indigo-300 hover:shadow-xs disabled:opacity-50"
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="truncate text-xs font-semibold text-slate-900 group-hover:text-indigo-700">
                    {sample.label}
                  </span>
                  <Play className="h-3.5 w-3.5 shrink-0 text-indigo-500" />
                </div>
                <p className="mt-1 line-clamp-2 text-[11px] leading-snug text-slate-500">
                  {sample.scenario}
                </p>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
