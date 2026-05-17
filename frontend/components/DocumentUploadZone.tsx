"use client";
// components/DocumentUploadZone.tsx
import { useCallback, useState } from "react";
import { useDropzone } from "react-dropzone";
import { api, type UploadResponse } from "@/lib/api";
import { useDocumentStatus } from "@/lib/websocket";

const ACCEPT = {
  "application/pdf": [".pdf"],
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
  "text/plain": [".txt"],
  "image/png": [".png"],
  "image/jpeg": [".jpg", ".jpeg"],
};

const FILE_ICONS: Record<string, string> = {
  pdf: "PDF",
  docx: "DOC",
  txt: "TXT",
  png: "IMG",
  jpg: "IMG",
  jpeg: "IMG",
};

interface UploadedFile {
  name: string;
  ext: string;
  size: number;
  response: UploadResponse | null;
  error: string | null;
  progress: "uploading" | "queued" | "processing" | "completed" | "failed";
}

function FileStatusRow({ file }: { file: UploadedFile }) {
  const { lastEvent, isComplete, isFailed } = useDocumentStatus(
    file.response?.document_id ?? null
  );

  const status = isFailed
    ? "failed"
    : isComplete
    ? "completed"
    : lastEvent?.status ?? file.progress;

  const statusColor =
    status === "completed"
      ? "text-emerald"
      : status === "failed"
      ? "text-crimson"
      : status === "processing"
      ? "text-amber"
      : "text-slate-400";

  const barWidth =
    status === "completed" ? 100 : status === "processing" ? 60 : status === "queued" ? 20 : 0;

  return (
    <div className="flex items-center gap-3 py-2 border-b border-slate-700 last:border-0">
      {/* File type badge */}
      <span className="font-mono text-[10px] bg-slate-700 text-slate-300 px-1.5 py-0.5 shrink-0 w-10 text-center" style={{ borderRadius: "2px" }}>
        {FILE_ICONS[file.ext] ?? "FILE"}
      </span>
      {/* Name + progress */}
      <div className="flex-1 min-w-0">
        <div className="flex justify-between items-center mb-1">
          <span className="text-xs text-slate-200 truncate font-mono">{file.name}</span>
          <span className={`font-mono text-[10px] tracking-widest ml-2 shrink-0 ${statusColor}`}>
            {status.toUpperCase()}
          </span>
        </div>
        <div className="h-1 bg-slate-700 w-full" style={{ borderRadius: "1px" }}>
          <div
            className="h-full transition-all duration-700"
            style={{
              width: `${barWidth}%`,
              backgroundColor:
                status === "completed" ? "#10B981" : status === "failed" ? "#C41E3A" : "#F59E0B",
              borderRadius: "1px",
            }}
          />
        </div>
      </div>
      {/* Size */}
      <span className="font-mono text-[10px] text-slate-500 shrink-0">
        {(file.size / 1024).toFixed(0)}KB
      </span>
    </div>
  );
}

interface DocumentUploadZoneProps {
  onUploadComplete?: (documentId: string) => void;
}

export default function DocumentUploadZone({ onUploadComplete }: DocumentUploadZoneProps) {
  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [error, setError] = useState<string | null>(null);

  const onDrop = useCallback(
    async (accepted: File[]) => {
      setError(null);
      for (const file of accepted) {
        const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
        const entry: UploadedFile = {
          name: file.name,
          ext,
          size: file.size,
          response: null,
          error: null,
          progress: "uploading",
        };
        setFiles((prev) => [entry, ...prev]);
        try {
          const res = await api.uploadDocument(file);
          setFiles((prev) =>
            prev.map((f) =>
              f.name === file.name && f.response === null
                ? { ...f, response: res, progress: "queued" }
                : f
            )
          );
          onUploadComplete?.(res.document_id);
        } catch (err: unknown) {
          const msg = err instanceof Error ? err.message : "Upload failed";
          setFiles((prev) =>
            prev.map((f) =>
              f.name === file.name && f.response === null
                ? { ...f, error: msg, progress: "failed" }
                : f
            )
          );
          setError(msg);
        }
      }
    },
    [onUploadComplete]
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: ACCEPT,
    maxSize: 50 * 1024 * 1024,
  });

  return (
    <div className="space-y-3">
      {/* Drop zone */}
      <div
        {...getRootProps()}
        className={`
          border-2 border-dashed p-8 text-center cursor-pointer transition-all
          ${isDragActive
            ? "border-crimson bg-crimson/5"
            : "border-slate-600 hover:border-slate-500 bg-slate-900/40"
          }
        `}
        style={{ borderRadius: "2px" }}
      >
        <input {...getInputProps()} />
        <div className="flex flex-col items-center gap-3">
          <div className="flex gap-2">
            {["PDF", "DOC", "TXT", "IMG"].map((t) => (
              <span key={t} className="font-mono text-[10px] border border-slate-600 text-slate-400 px-2 py-1" style={{ borderRadius: "2px" }}>
                {t}
              </span>
            ))}
          </div>
          <p className="font-mono text-xs text-slate-400 tracking-wider">
            {isDragActive ? (
              <span className="text-crimson">DROP TO UPLOAD</span>
            ) : (
              "DRAG & DROP OR CLICK TO SELECT"
            )}
          </p>
          <p className="font-mono text-[10px] text-slate-600">
            PDF · DOCX · TXT · PNG · JPEG · MAX 50MB
          </p>
        </div>
      </div>

      {/* Error */}
      {error && (
        <p className="font-mono text-xs text-crimson border border-crimson/30 px-3 py-2 bg-crimson/5" style={{ borderRadius: "2px" }}>
          ⚠ {error}
        </p>
      )}

      {/* File list */}
      {files.length > 0 && (
        <div className="border border-slate-700 bg-slate-900" style={{ borderRadius: "2px" }}>
          <div className="px-3 py-2 border-b border-slate-700">
            <span className="font-mono text-[10px] text-slate-500 tracking-widest uppercase">
              Uploads ({files.length})
            </span>
          </div>
          <div className="px-3">
            {files.map((f, i) => (
              <FileStatusRow key={`${f.name}-${i}`} file={f} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
