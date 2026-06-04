// HOD dashboard: department-wide overview.
import { useEffect, useState } from "react";
import { api } from "../../api";
import { Card, CardContent } from "../../components/ui/card";
import { Users, GraduationCap, Stethoscope, Megaphone } from "lucide-react";
import { useAuth } from "../../store/auth";
import { Link } from "react-router-dom";

function Stat({ icon: Icon, label, value }) {
  return (
    <Card><CardContent className="p-6">
      <div className="flex items-center justify-between">
        <div className="text-xs uppercase tracking-widest text-muted-foreground">{label}</div>
        <Icon className="w-4 h-4 text-accent" />
      </div>
      <div className="text-5xl font-display font-bold num mt-4">{value}</div>
    </CardContent></Card>
  );
}

export default function HODDashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState({ students: 0, teachers: 0, medicals: 0, alerts: 0 });

  useEffect(() => {
    (async () => {
      try {
        const [s, t, m, a] = await Promise.all([
          api.get("/users", { params: { role: "student", department: user.department, page_size: 1 } }),
          api.get("/users", { params: { role: "teacher", department: user.department, page_size: 1 } }),
          api.get("/medical"),
          api.get("/alerts"),
        ]);
        setStats({
          students: s.data.total,
          teachers: t.data.total,
          medicals: m.data.filter((r) => r.status === "pending").length,
          alerts: a.data.length,
        });
      } catch {}
    })();
  }, [user?.department]);

  return (
    <div className="space-y-8" data-testid="hod-dashboard">
      <div>
        <div className="text-xs uppercase tracking-widest text-accent">Department</div>
        <h1 className="text-4xl font-display font-bold mt-1">{user?.department}</h1>
        <p className="text-muted-foreground mt-1">Running this department as {user?.name}.</p>
      </div>
      <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Link to="/admin/users"><Stat icon={GraduationCap} label="Students" value={stats.students} /></Link>
        <Link to="/admin/users"><Stat icon={Users} label="Teachers" value={stats.teachers} /></Link>
        <Link to="/medical"><Stat icon={Stethoscope} label="Pending medicals" value={stats.medicals} /></Link>
        <Link to="/announcements"><Stat icon={Megaphone} label="Active alerts" value={stats.alerts} /></Link>
      </div>
    </div>
  );
}
