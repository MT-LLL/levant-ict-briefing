import { Users } from "lucide-react";
import { PeopleTable } from "@/components/people-table";
import people from "@/data/people.json";
import audit from "@/config/people-role-audit.json";

export default function PeoplePage() {
  return <><div className="hero"><div><div className="eyebrow">Government Stakeholder Monitor</div><h1>政府人员监控</h1><p>三国元首、内阁与重点 ICT 监管岗位。职务复核与社媒账号复核分别记录。</p></div><span className="chip"><Users size={13} style={{display:"inline",marginRight:5}}/>{people.length} 个岗位 · 职务复核 {audit.checkedOn}</span></div><PeopleTable data={people}/></>;
}
