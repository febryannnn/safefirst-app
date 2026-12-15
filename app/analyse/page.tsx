"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, ScanSearch } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { UploadCard } from "@/components/upload-card";
import { PPE_LABEL } from "@/components/status";
import { getHealth } from "@/lib/api";
import type { Health } from "@/lib/types";

export default function Analyse() {
  const [health, setHealth] = useState<Health | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { getHealth().then(setHealth).catch(() => setErr(true)); }, []);

  return (
    <div className="wrap space-y-8 pb-16 pt-14">
      <div className="max-w-2xl space-y-2">
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">Analyze PPE compliance</h1>
        <p className="text-muted-foreground">Upload CCTV footage. The system detects workers, checks the required PPE per person, then assesses scene-level safety rules.</p>
      </div>
      {err && (
        <Alert variant="destructive"><AlertTriangle /><AlertTitle>The server could not be reached</AlertTitle>
          <AlertDescription>Check NEXT_PUBLIC_API_BASE_URL or try again. A sleeping GPU server needs a moment to start.</AlertDescription></Alert>
      )}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3"><UploadCard health={health} /></div>
        <Card className="lg:col-span-2 self-start">
          <CardHeader><CardTitle className="flex items-center gap-2"><ScanSearch className="size-4" /> What is detected</CardTitle></CardHeader>
          <CardContent className="space-y-4 text-sm">
            {!health && !err ? <Skeleton className="h-24 w-full" /> : health && (
              <>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="secondary">Worker</Badge>
                  {(Object.keys(PPE_LABEL) as (keyof typeof PPE_LABEL)[]).map((p) => <Badge key={p} variant={health.required_ppe.includes(p) ? "default" : "outline"}>{PPE_LABEL[p]}{health.required_ppe.includes(p) ? " · required" : ""}</Badge>)}
                </div>
                <dl className="space-y-2">
                  <div className="flex justify-between"><dt className="text-muted-foreground">Detector</dt><dd className="font-medium">{health.detector}</dd></div>
                  <div className="flex justify-between"><dt className="text-muted-foreground">Scene analysis (VLM)</dt><dd className="font-medium">{health.vlm_status === "ok" ? (health.vlm_mode === "mock" ? "Sample data" : "Active") : "Unavailable"}</dd></div>
                </dl>
              </>
            )}
            <p className="text-xs text-muted-foreground">“Uncertain” appears when a worker is too small, cut off, or tracked too briefly.</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
