// Admin dashboard: stats overview.
import { useEffect, useState } from "react";
import { api } from "../../api";
import { Card, CardContent } from "../../components/ui/card";
import { Users, BookOpen, Calendar, AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";

function Stat({ icon: Icon, label, value, hint, to }) {
  const inner = (
    <Card className="hover:border-accent transition-colors h-full">
      <CardContent className="p-6">
        <div className="flex items-center justify-between">
          <div className="text-xs uppercase tracking-widest text-muted-foreground">{label}</div>
          <Icon className="w-4 h-4 text-accent" />
        </div>
        <div className="text-5xl font-display font-bold num mt-4">{value}</div>
        {hint && <div className="text-xs text-muted-foreground mt-2">{hint}</div>}
      </CardContent>
    </Card>
  );
  return to ? <Link to={to}>{inner}</Link> : inner;
}

export default function AdminDashboard() {
  const [stats, setStats] = useState({ users: 0, subjects: 0, holidays: 0, alerts: 0 });

  useEffect(() => {
    (async () => {
      try {
        const [u, s, h, a] = await Promise.all([
          api.get("/users", { params: { page_size: 1 } }),
          api.get("/subjects"),
          api.get("/holidays"),
          api.get("/alerts"),
        ]);
        setStats({
          users: u.data.total,
          subjects: s.data.length,
          holidays: h.data.length,
          alerts: a.data.length,
        });
      } catch {}
    })();
  }, []);

  return (
    <div className="space-y-8" data-testid="admin-dashboard">
      <div>
        <h1 className="text-4xl font-display font-bold">Control center</h1>
        <p className="text-muted-foreground mt-1">System-wide overview.</p>
      </div>
      <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat icon={Users} label="Total users" value={stats.users} hint="All roles combined" to="/admin/users" />
        <Stat icon={BookOpen} label="Subjects" value={stats.subjects} hint="Across departments" />
        <Stat icon={Calendar} label="Holidays" value={stats.holidays} to="/holidays" />
        <Stat icon={AlertTriangle} label="Active alerts" value={stats.alerts} to="/announcements" />
      </div>
    </div>
  );
}
