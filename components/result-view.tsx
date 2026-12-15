"use client";

import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, HelpCircle, Loader2, Users, XCircle } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { mediaUrl, USE_MOCK } from "@/lib/api";
import type { DetectionResult, PPEName, Worker } from "@/lib/types";
import { WorkerDialog } from "./worker-dialog";
import { PPE_LABEL, PpeCell, StatusBadge } from "./status";

const EVENT_LABEL = (e: string) => {
  const [ppe] = e.split("_missing");
  return `${PPE_LABEL[ppe as PPEName] ?? ppe} not detected`;
};
const fmtT = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function Stat({ icon: Icon, label, value, tone }: { icon: typeof Users; label: string; value: number; tone: string }) {
  return (
    <Card size="sm">
      <CardContent className="flex items-center gap-3">
        <span className={`grid size-9 place-items-center rounded-lg ${tone}`}><Icon className="size-4.5" /></span>
        <div><p className="text-2xl font-semibold leading-none tabular-nums">{value}</p><p className="mt-1 text-xs text-muted-foreground">{label}</p></div>
      </CardContent>
    </Card>
  );
}

export function ResultView({ r }: { r: DetectionResult }) {
  const video = useRef<HTMLVideoElement>(null);
  const [open, setOpen] = useState<Worker | null>(null);
  const seek = (t: number) => { if (video.current) { video.current.currentTime = t; video.current.play(); video.current.scrollIntoView({ behavior: "smooth", block: "center" }); } };
  const isVideo = r.media.type === "video";
  const count = (s: string) => r.workers.filter((w) => w.status === s).length;
  const cols = (Object.keys(PPE_LABEL) as PPEName[]).filter((p) => r.required_ppe.includes(p));
  const url = r.media.annotated_url ? mediaUrl(r.media.annotated_url) : "";

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat icon={Users} label="Workers detected" value={r.workers.length} tone="bg-muted" />
        <Stat icon={CheckCircle2} label="Compliant" value={count("patuh")} tone="bg-emerald-50 text-emerald-700" />
        <Stat icon={XCircle} label="Non-compliant" value={count("tidak_patuh")} tone="bg-red-50 text-red-700" />
        <Stat icon={HelpCircle} label="Uncertain" value={count("tidak_pasti")} tone="bg-amber-50 text-amber-700" />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader><CardTitle>{isVideo ? "Annotated video" : "Annotated image"}</CardTitle>
            <CardDescription>Green: compliant · Red: non-compliant · Amber: uncertain · Blue: PPE detected</CardDescription></CardHeader>
          <CardContent>
            {!url ? (
              <div className="grid aspect-video place-items-center rounded-lg border border-dashed text-sm text-muted-foreground">
                {USE_MOCK ? "Sample mode: no annotated media" : "Media unavailable"}
              </div>
            ) : isVideo ? (
              <video ref={video} src={url} controls playsInline className="w-full rounded-lg bg-black" />
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={url} alt="PPE detection result" className="w-full rounded-lg" />
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Processing details</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            {[
              ["Detector", r.model.detector], ["Tracker", isVideo ? r.model.tracker : "—"],
              ["VLM", r.model.vlm ?? "—"], ["PPE checked", r.required_ppe.map((p) => PPE_LABEL[p]).join(", ")],
              ["Resolution", `${r.media.width}×${r.media.height}`],
              ...(isVideo ? [["Duration", `${r.media.duration_s}s @ ${r.media.fps} fps`]] : []),
              ["Processing time", `${r.processing_s}s`],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b pb-2 last:border-0"><span className="text-muted-foreground">{k}</span><span className="text-right font-medium">{v}</span></div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Tabs defaultValue="workers">
        <TabsList>
          <TabsTrigger value="workers">Workers ({r.workers.length})</TabsTrigger>
          <TabsTrigger value="scene">Scene violations ({r.scene_violations.length})</TabsTrigger>
          {isVideo && <TabsTrigger value="timeline">Timeline ({r.timeline.length})</TabsTrigger>}
        </TabsList>

        <TabsContent value="workers">
          <Card><CardContent className="pt-2">
            {r.workers.length === 0 ? <p className="py-10 text-center text-sm text-muted-foreground">No workers detected.</p> : (
              <Table>
                <TableHeader><TableRow>
                  <TableHead>Worker</TableHead>
                  {cols.map((p) => <TableHead key={p}>{PPE_LABEL[p]}</TableHead>)}
                  <TableHead>Status</TableHead>
                </TableRow></TableHeader>
                <TableBody>
                  {r.workers.map((w) => (
                    <TableRow key={w.worker_id} tabIndex={0}
                      className="cursor-pointer focus-visible:bg-muted/50 focus-visible:outline-none"
                      onClick={() => setOpen(w)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setOpen(w); } }}>
                      <TableCell className="font-medium">
                        <span className="flex items-center gap-3">
                          {w.crop_url && (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img src={mediaUrl(w.crop_url)} alt="" className="h-12 w-9 rounded-md bg-muted object-cover" />
                          )}
                          Worker {w.worker_id}
                        </span>
                      </TableCell>
                      {cols.map((p) => <TableCell key={p}><PpeCell value={w.ppe[p]} /></TableCell>)}
                      <TableCell><StatusBadge status={w.status} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
            <p className="px-2 pb-2 pt-3 text-xs text-muted-foreground">Click a worker for the full report and a cropped photo. PPE columns follow your selection at upload. “Uncertain”: the person is too small, cut off, or tracked too briefly.</p>
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="scene">
          <Card><CardContent className="space-y-3 pt-4">
            {r.vlm_status === "pending" && (
              <Alert><Loader2 className="animate-spin" /><AlertTitle>Scene analysis (VLM) is running</AlertTitle><AlertDescription>The detector result is already available above; this tab fills in automatically.</AlertDescription></Alert>
            )}
            {(r.vlm_status === "unavailable" || r.vlm_status === "timeout") && (
              <Alert variant="destructive"><AlertTriangle /><AlertTitle>{r.vlm_status === "timeout" ? "The VLM timed out" : "The VLM service is unavailable"}</AlertTitle>
                <AlertDescription>The PPE detection result is still valid. Scene-level safety rules cannot be shown.</AlertDescription></Alert>
            )}
            {r.vlm_status === "ok" && r.scene_violations.length === 0 && <p className="py-8 text-center text-sm text-muted-foreground">No scene violations reported.</p>}
            {r.scene_violations.map((v, i) => (
              <div key={i} className="flex items-start gap-3 rounded-lg border p-3">
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-600" />
                <div className="min-w-0 flex-1 text-sm">
                  <p className="font-medium">{v.description}</p>
                  <p className="mt-1 text-xs text-muted-foreground">Rule {v.rule_id} · frame {v.frame_index}{v.worker_ids.length ? ` · Worker ${v.worker_ids.join(", ")}` : ""}</p>
                </div>
                <Badge variant="secondary">{Math.round(v.confidence * 100)}%</Badge>
              </div>
            ))}
            {r.vlm_status === "ok" && r.model.vlm?.includes("mock") && <p className="text-xs text-muted-foreground">Note: VLM output is still sample (dummy) data until the team's VLM service is connected.</p>}
          </CardContent></Card>
        </TabsContent>

        {isVideo && (
          <TabsContent value="timeline">
            <Card><CardContent className="pt-4">
              {r.timeline.length === 0 ? <p className="py-8 text-center text-sm text-muted-foreground">No PPE violation events.</p> : (
                <ul className="divide-y">
                  {r.timeline.map((e, i) => (
                    <li key={i}>
                      <button className="flex w-full items-center gap-3 px-1 py-2.5 text-left text-sm hover:bg-muted/50"
                        onClick={() => seek(e.t)}>
                        <Clock className="size-4 text-muted-foreground" />
                        <span className="w-12 tabular-nums text-muted-foreground">{fmtT(e.t)}</span>
                        <span className="font-medium">Worker {e.worker_id}</span>
                        <span className="text-red-700">{EVENT_LABEL(e.event)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent></Card>
          </TabsContent>
        )}
      </Tabs>
      <WorkerDialog r={r} worker={open} onClose={() => setOpen(null)} onSeek={seek} />
    </div>
  );
}
