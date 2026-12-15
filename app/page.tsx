import Image from "next/image";
import Link from "next/link";
import { ArrowRight, Check, FileVideo, HardHat, Hand, Glasses, Shirt, User } from "lucide-react";
import { AppFrame, DarkStatus } from "@/components/app-frame";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const CLASSES = [
  { icon: User, name: "Worker", note: "The base for counting and tracking each person." },
  { icon: HardHat, name: "Helmet", note: "On the worker's head." },
  { icon: Shirt, name: "Vest", note: "On the worker's torso." },
  { icon: Hand, name: "Gloves", note: "On one or both hands." },
  { icon: Glasses, name: "Goggles", note: "Worn on the face." },
];

export default function Home() {
  return (
    <>
      {/* 1. HERO */}
      <section className="pb-20 pt-16 sm:pt-24">
        <div className="wrap">
          <div data-enter className="mx-auto flex max-w-4xl flex-col items-center text-center">
            {/* <span className="rounded-full border bg-card px-3.5 py-1 text-[13px] text-muted-foreground">PCVK Final Project · ITS</span> */}
            <h1 className="mt-6 text-[clamp(2.6rem,5vw,5.5rem)] leading-[1.02]">Keep Safety by Checking Every Worker on Camera.</h1>
            <p className="mt-6 max-w-2xl text-lg text-foreground/75 sm:text-xl">
              Upload a photo or video, choose the PPE that is required, and see which workers comply. In video, every worker is tracked from first frame to last.
            </p>
            <div className="mt-9 flex flex-wrap justify-center gap-3">
              <Link href="/analyse" className={buttonVariants({ size: "lg" })}>Analyze footage <ArrowRight className="size-4" /></Link>
              <Link href="/docs" className={buttonVariants({ size: "lg", variant: "secondary" })}>Read the docs</Link>
            </div>
          </div>

          <div data-enter className="relative mt-16 overflow-hidden rounded-[28px] bg-[#2a2723]">
            <Image src="/photos/cctv-excavation.jpg" alt="" fill priority sizes="(min-width:1280px) 1200px, 100vw" className="object-cover opacity-80" />
            <div className="absolute inset-0 bg-black/35" />
            <div className="relative px-4 py-10 sm:px-12 sm:py-16">
              <AppFrame title="Analysis result · image" className="mx-auto max-w-5xl">
                <div className="grid md:grid-cols-5">
                  <div className="relative aspect-[3/2] md:col-span-3">
                    <Image src="/photos/result-deck.jpg" alt="CCTV view of four workers on a concrete deck, one without a helmet flagged in red" fill sizes="(min-width:1024px) 640px, 100vw" className="object-cover" />
                  </div>
                  <div className="space-y-3 p-5 md:col-span-2">
                    <p className="text-xs text-white/50">PPE checked: helmet, vest</p>
                    {[["Worker 1", "tidak_patuh", "Helmet not detected."], ["Worker 2", "patuh", "Helmet and vest detected."], ["Worker 3", "patuh", "Helmet and vest detected."], ["Worker 4", "patuh", "Helmet and vest detected."]].map(([n, s, d]) => (
                      <div key={n} className="rounded-xl bg-white/5 px-4 py-3">
                        <div className="flex items-center justify-between"><span className="font-medium">{n}</span><DarkStatus s={s as "patuh" | "tidak_patuh"} /></div>
                        <p className="mt-1 text-sm text-white/60">{d}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </AppFrame>
            </div>
          </div>
        </div>
      </section>

      {/* 2. DARK BAND: result UI */}
      <section className="bg-[#0f1012] py-24 text-white">
        <div className="wrap">
          <div className="grid gap-8 md:grid-cols-2 md:items-end">
            <h2 className="text-4xl leading-[1.08] sm:text-5xl">Every worker gets a status of their own</h2>
            <div>
              <p className="text-lg text-white/70">
                Each worker gets a row: which PPE is present, which is missing, and the resulting status. In video, events land on a timeline you can click to jump to that second.
              </p>
              <Link href="/docs#results" className="draw mt-4 inline-flex items-center gap-2 pb-0.5 text-white">See the result format <ArrowRight className="size-4" /></Link>
            </div>
          </div>

          <AppFrame title="SafeFirst / Analysis result" className="mt-14">
            <div className="grid lg:grid-cols-5">
              <div className="zoom relative aspect-[3/2] overflow-hidden lg:col-span-3">
                <Image src="/photos/result-site.jpg" alt="CCTV view of a site where two workers without vests are flagged in red" fill sizes="(min-width:1024px) 720px, 100vw" className="object-cover" />
              </div>
              <div className="p-6 lg:col-span-2">
                <div className="grid grid-cols-[1fr_auto_auto] items-center gap-x-8 gap-y-4 text-sm">
                  <span className="text-white/45">Worker</span><span className="text-white/45">Helmet</span><span className="text-white/45">Vest</span>
                  {[["Worker 1", true, true], ["Worker 2", true, false], ["Worker 3", true, false], ["Worker 4", true, true]].map(([n, h, v]) => (
                    <div key={String(n)} className="contents">
                      <span className="font-medium">{String(n)}</span>
                      {[h, v].map((ok, i) => ok ? <Check key={i} className="size-4 text-emerald-300" aria-label="Present" /> : <span key={i} className="text-red-300">Missing</span>)}
                    </div>
                  ))}
                </div>
                <div className="mt-6 space-y-2 border-t border-white/10 pt-5">
                  <div className="flex items-center justify-between rounded-xl bg-white/5 px-4 py-3"><span>2 workers</span><DarkStatus s="patuh" /></div>
                  <div className="flex items-center justify-between rounded-xl bg-white/5 px-4 py-3"><span>2 workers</span><DarkStatus s="tidak_patuh" /></div>
                </div>
              </div>
            </div>
          </AppFrame>
        </div>
      </section>

      {/* 3. THREE STEPS */}
      <section className="py-24">
        <div className="wrap">
          <h2 className="text-4xl sm:text-5xl">Check footage in 3 steps</h2>
          <div className="mt-12 grid gap-8 md:grid-cols-3">
            {[
              { n: 1, t: "Upload footage", d: "A photo or video from the construction area." },
              { n: 2, t: "Choose the PPE", d: "Tick the PPE that is required in that area." },
              { n: 3, t: "Read the result", d: "A status per worker and a timeline of events." },
            ].map((s) => (
              <div key={s.n}>
                <span className="grid size-8 place-items-center rounded-full border text-sm">{s.n}</span>
                <h3 className="mt-3 text-xl">{s.t}</h3>
                <p className="mt-1 text-muted-foreground">{s.d}</p>
                <div className="lift mt-6 flex h-52 items-center rounded-[28px] bg-card p-5 ring-1 ring-foreground/10">
                  <div className="w-full rounded-2xl bg-popover p-4 text-sm shadow-sm">
                    {s.n === 1 && (
                      <div className="flex items-center gap-3">
                        <span className="grid size-10 place-items-center rounded-lg bg-muted"><FileVideo className="size-5" /></span>
                        <div><p className="font-medium">cctv-footage.mp4</p><p className="text-muted-foreground">Ready to analyze</p></div>
                      </div>
                    )}
                    {s.n === 2 && (
                      <ul className="space-y-2.5">
                        {[["Helmet", true], ["Vest", true], ["Gloves", false], ["Goggles", false]].map(([l, on]) => (
                          <li key={String(l)} className="flex items-center gap-2.5">
                            <span className={cn("grid size-4.5 place-items-center rounded-[5px] border", on && "border-primary bg-primary text-primary-foreground")}>{on && <Check className="size-3" />}</span>{l}
                          </li>
                        ))}
                      </ul>
                    )}
                    {s.n === 3 && (
                      <ul className="space-y-2.5">
                        <li className="flex items-center justify-between"><span>Worker 1</span><span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800">Compliant</span></li>
                        <li className="flex items-center justify-between"><span>Worker 2</span><span className="rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-medium text-red-800">Non-compliant</span></li>
                      </ul>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 4. CLASSES */}
      <section className="pb-24">
        <div className="wrap grid gap-10 lg:grid-cols-2 lg:items-center">
          <div className="zoom relative aspect-[3/2] overflow-hidden rounded-[28px]">
            <Image src="/photos/cctv-site.jpg" alt="Elevated CCTV-style view of a construction site with workers, an excavator and stacked rebar" fill sizes="(min-width:1024px) 600px, 100vw" className="object-cover" />
          </div>
          <div>
            <h2 className="text-4xl sm:text-5xl">Five object classes from one model</h2>
            <ul className="mt-8 divide-y">
              {CLASSES.map((c) => (
                <li key={c.name} className="flex items-center gap-4 py-3.5">
                  <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-card ring-1 ring-foreground/10"><c.icon className="size-5" /></span>
                  <div><p className="font-medium">{c.name}</p><p className="text-sm text-muted-foreground">{c.note}</p></div>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* 5. CLOSE */}
      <section className="pb-24">
        <div className="wrap">
          <div className="relative isolate overflow-hidden rounded-[28px] bg-[#1b1a18] px-6 py-20 text-center text-white sm:py-28">
            <Image src="/photos/cctv-deck.jpg" alt="" fill sizes="1200px" className="-z-10 object-cover opacity-45" />
            <div className="absolute inset-0 -z-10 bg-black/55" />
            <h2 className="mx-auto max-w-2xl text-4xl sm:text-5xl">Check your own site footage</h2>
            <p className="mx-auto mt-4 max-w-md text-white/75">No account needed. Upload one photo or video and see the result.</p>
            <Link href="/analyse" className={cn(buttonVariants({ size: "lg" }), "mt-8")}>Analyze footage <ArrowRight className="size-4" /></Link>
          </div>
        </div>
      </section>
    </>
  );
}
