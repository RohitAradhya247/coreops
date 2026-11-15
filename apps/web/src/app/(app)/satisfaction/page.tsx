import { PageHeader } from "@/components/page/page-header";
import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";

export default async function Page() {
  await requirePage("satisfaction");
  return <PageHeader page={pageById("satisfaction")} meta={await getMeta()} />;
}
