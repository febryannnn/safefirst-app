"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { FileVideo, ImageIcon, Loader2, UploadCloud, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { PPE_LABEL } from "@/components/status";
import { uploadMedia } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Health, ModelId, PPEName } from "@/lib/types";

const MODELS: { id: ModelId; label: string; note: string }[] = [
  { id: "rfdetr", label: "RF-DETR Medium", note: "Transformer detector, 896 px input." },
  { id: "yolo", label: "YOLO26 Medium", note: "YOLO detector, 1280 px input." },
];
const PPE_ALL = Object.keys(PPE_LABEL) as PPEName[];

const IMG = ["image/jpeg", "image/png", "image/webp", "image/bmp"];
const VID = ["video/mp4", "video/quicktime", "video/x-msvideo", "video/x-matroska", "video/webm"];

export function UploadCard({ health }: { health: Health | null }) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const maxMb = health?.limits.max_upload_mb ?? 100;
  const [ppe, setPpe] = useState<PPEName[]>(["helmet", "vest"]);
  const [model, setModel] = useState<ModelId>("rfdetr");
  const [vlm, setVlm] = useState(false);
  const vlmOn = health?.vlm?.enabled === true;
  const [preview, setPreview] = useState<string | null>(null);
  const touched = useRef(false);

  // Default selection follows the server config unless the user changed it.
  useEffect(() => { if (health && !touched.current) setPpe(health.required_ppe); }, [health]);
  useEffect(() => {
    if (!file) return setPreview(null);
    const u = URL.createObjectURL(file);
    setPreview(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  // cacheComponents keeps this page alive (hidden) while a job page is open. Clear the upload when
  // it is hidden or shown again, so "New analysis" always starts from an empty form.
  useEffect(() => {
    const reset = () => { setFile(null); setProgress(null); setDrag(false); if (input.current) input.current.value = ""; };
    reset();
    return reset;
  }, []);
  const toggle = (p: PPEName, on: boolean) => { touched.current = true; setPpe((cur) => (on ? [...cur, p] : cur.filter((x) => x !== p))); };

  function pick(f: File | undefined) {
    if (!f) return;
    if (!IMG.includes(f.type) && !VID.includes(f.type)) return void toast.error("Unsupported format. Use an image (JPG/PNG/WebP) or a video (MP4/MOV/WebM).");
    if (f.size > maxMb * 1024 * 1024) return void toast.error(`File is larger than ${maxMb} MB.`);
    setFile(f);
  }

  async function submit() {
    if (!file) return;
    const kind = IMG.includes(file.type) ? "image" : "video";
    setProgress(0);
    try {
      const id = await uploadMedia(file, kind, PPE_ALL.filter((p) => ppe.includes(p)), model, vlmOn && vlm, setProgress);
      router.push(`/jobs/${id}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Upload failed");
      setProgress(null);
    }
  }

  const busy = progress !== null;
  const isImg = file && IMG.includes(file.type);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Upload an image or a video</CardTitle>
        <CardDescription>CCTV footage of a construction area. Up to {maxMb} MB{health ? `, videos up to ${health.limits.max_duration_s} seconds` : ""}.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {!file ? (
          <button
            type="button"
            onClick={() => input.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
            className={`flex h-56 w-full flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed text-sm transition-colors ${drag ? "border-primary bg-muted" : "border-border hover:bg-muted/50"}`}
          >
            <UploadCloud className="size-9 text-muted-foreground" />
            <span className="font-medium">Drag a file here or click to choose</span>
            <span className="text-muted-foreground">JPG, PNG, WebP · MP4, MOV, WebM</span>
          </button>
        ) : (
          <div className="space-y-3">
            <div className="relative overflow-hidden rounded-xl border bg-muted/40">
              {preview && (isImg ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={preview} alt="Image preview" className="mx-auto max-h-80 w-auto object-contain" />
              ) : (
                <video src={preview} controls muted playsInline className="mx-auto max-h-80 w-full bg-black" />
              ))}
              {!busy && <Button variant="secondary" size="icon" className="absolute right-2 top-2" onClick={() => setFile(null)} aria-label="Choose another file"><X className="size-4" /></Button>}
            </div>
            <p className="flex items-center gap-2 text-xs text-muted-foreground">
              {isImg ? <ImageIcon className="size-3.5" /> : <FileVideo className="size-3.5" />}
              <span className="truncate">{file.name}</span> · {(file.size / 1024 / 1024).toFixed(1)} MB
            </p>
            <fieldset className="space-y-2 rounded-xl border p-4" disabled={busy}>
              <legend className="px-1 text-sm font-medium">Detection model</legend>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {MODELS.map((m) => (
                  <label key={m.id} className={cn("cursor-pointer rounded-xl border p-3 text-sm transition-colors has-[:checked]:border-primary has-[:checked]:bg-primary/5", busy && "opacity-60")}>
                    <input type="radio" name="model" className="sr-only" checked={model === m.id} onChange={() => setModel(m.id)} />
                    <span className="block font-medium">{m.label}</span>
                    <span className="block text-xs text-muted-foreground">{m.note}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset className="space-y-2 rounded-xl border p-4" disabled={busy}>
              <legend className="px-1 text-sm font-medium">Which PPE should be detected?</legend>
              <div className="grid grid-cols-2 gap-2.5">
                {PPE_ALL.map((p) => (
                  <label key={p} className="flex cursor-pointer items-center gap-2 text-sm">
                    <Checkbox checked={ppe.includes(p)} onCheckedChange={(v) => toggle(p, v === true)} />
                    {PPE_LABEL[p]}
                  </label>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">Workers are always detected. A worker is non-compliant if any selected PPE is missing.</p>
            </fieldset>
            {vlmOn && (
              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border p-4 text-sm">
                <Checkbox className="mt-0.5" checked={vlm} disabled={busy} onCheckedChange={(v) => setVlm(v === true)} />
                <span>
                  <span className="block font-medium">Add scene-aware VLM check</span>
                  <span className="block text-xs text-muted-foreground">
                    Recognizes the work area and checks site rules with a vision-language model. The required PPE then also follows the area. Slower: the first request can take several minutes while the model loads.
                  </span>
                </span>
              </label>
            )}
          </div>
        )}
        <input ref={input} type="file" hidden accept={[...IMG, ...VID].join(",")} onChange={(e) => pick(e.target.files?.[0])} />
        {busy && (
          <div className="space-y-1.5">
            <Progress value={Math.round(progress * 100)} />
            <p className="text-xs text-muted-foreground">{progress < 1 ? `Uploading… ${Math.round(progress * 100)}%` : "Processing on the server… the first request can take a few minutes while the GPU starts."}</p>
          </div>
        )}
        <Button className="w-full" size="lg" disabled={!file || busy || ppe.length === 0} onClick={submit}>
          {busy ? <><Loader2 className="size-4 animate-spin" /> Processing…</> : "Analyze PPE compliance"}
        </Button>
      </CardContent>
    </Card>
  );
}
