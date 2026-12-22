import { WeeklyBriefing, type Focus, type ArchiveEntry } from "@/components/weekly-briefing";
import type { Day } from "@/components/daily-timeline";
import daily from "@/public/data/daily-intelligence.json";
import archive from "@/data/archive.json";

export default function BriefingsPage(){
 const entries=Object.entries(daily.days).map(([date,d])=>({...d,date})) as Day[];
 const focus=(daily as unknown as {currentFocus?:Focus}).currentFocus;
 return <WeeklyBriefing days={entries} updatedAt={daily.updatedAt} focus={focus} archive={archive as ArchiveEntry[]}/>;
}
