import { DemoExperience } from "@/components/app/demo-experience";

export const metadata = {
  title: "Public demo",
  description:
    "Explore Revora AI with bundled synthetic fixtures. No account, private data, or model calls.",
};

export const instant = false;

export default function DemoPage() {
  return <DemoExperience />;
}
