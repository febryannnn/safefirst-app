import { Suspense } from "react";
import { JobView } from "@/components/job-view";

async function Loaded({ params }: { params: PageProps<"/jobs/[id]">["params"] }) {
  const { id } = await params;
  return <JobView id={id} />;
}

export default function JobPage(props: PageProps<"/jobs/[id]">) {
  return (
    <Suspense fallback={null}>
      <Loaded params={props.params} />
    </Suspense>
  );
}
