"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowLeft } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { ResultView } from "@/components/result-view";
import { ApiError, getJob } from "@/lib/api";
import type { Job } from "@/lib/types";

const Wrap = ({ children }: { children: React.ReactNode }) => <div className="wrap pb-16 pt-14">{children}</div>;

export function JobView({ id }: { id: string }) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const doneAt = useRef<number | null>(null);

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    let fails = 0;
    const tick = async () => {
      try {
        const j = await getJob(id);
        fails = 0;
        if (stop) return;
        setJob(j);
        if (j.status === "failed") return;
        if (j.status === "done") {
          doneAt.current ??= Date.now();
          // lanjut polling selama VLM masih berjalan (maks 3 menit)
          if (j.result?.vlm_status !== "pending" || Date.now() - doneAt.current > 180_000) return;
        }
      } catch (e) {
        if (e instanceof ApiError && /not found/.test(e.message)) return void setError(e.message);
        if (++fails >= 5) return void setError(e instanceof Error ? e.message : "Failed to load the job");
      }
      timer = setTimeout(tick, 1500);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [id]);

  const back = <Link href="/analyse" className={buttonVariants({ variant: "ghost", size: "sm" })}><ArrowLeft className="size-4" /> New analysis</Link>;

  if (error || job?.status === "failed")
    return (
      <Wrap><div className="space-y-4">{back}
        <Alert variant="destructive"><AlertTriangle /><AlertTitle>Processing failed</AlertTitle><AlertDescription>{error ?? job?.error ?? "Something went wrong."}</AlertDescription></Alert>
      </div></Wrap>
    );

  return (
    <Wrap><div className="space-y-6">
      <div className="flex items-center justify-between">{back}<code className="text-xs text-muted-foreground">job {id}</code></div>
      {job?.status === "done" && job.result ? (
        <ResultView r={job.result} />
      ) : (
        <div className="space-y-6">
          <div className="space-y-2">
            <p className="text-sm font-medium">{!job || job.status === "queued" ? "Waiting for the GPU server…" : "Processing…"}</p>
            <Progress value={Math.round((job?.progress ?? 0) * 100)} />
            <p className="text-xs text-muted-foreground">A sleeping server can take a few minutes to start on the first request.</p>
          </div>
          <div className="grid grid-cols-4 gap-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-16" />)}</div>
          <Skeleton className="aspect-video w-full max-w-3xl" />
        </div>
      )}
    </div></Wrap>
  );
}
