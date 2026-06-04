// Login page: userId + password, links to forgot-password.
import { useState } from "react";
import { useAuth } from "../../store/auth";
import { useNavigate, Link } from "react-router-dom";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "sonner";
import { GraduationCap, ArrowRight } from "lucide-react";

export default function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [userId, setUserId] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    const res = await login(userId.trim(), password);
    setLoading(false);
    if (res.ok) {
      toast.success(`Welcome back, ${res.user.name}`);
      if (res.user.first_login) nav("/first-login");
      else {
        const r = res.user.role;
        if (r === "admin") nav("/admin");
        else if (r === "hod") nav("/hod");
        else if (r === "teacher") nav("/teacher");
        else nav("/student");
      }
    } else {
      toast.error(res.error);
    }
  };

  const quickFill = (uid, pw) => { setUserId(uid); setPassword(pw); };

  return (
    <div className="min-h-screen grid md:grid-cols-2">
      {/* Left decorative panel - always deep ink regardless of theme */}
      <div className="hidden md:flex flex-col justify-between p-12 relative overflow-hidden grain text-[#F5E9CF]" style={{ background: "linear-gradient(135deg, #0B0E1F 0%, #1A1F4D 100%)" }}>
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-accent text-accent-foreground grid place-items-center font-display font-bold text-lg">A</div>
          <div>
            <div className="font-display font-bold text-xl">Attenzo</div>
            <div className="text-xs opacity-70">Attendance OS for campuses</div>
          </div>
        </div>
        <div>
          <div className="text-5xl font-display font-bold leading-tight">
            Attendance, <br/> without the paperwork.
          </div>
          <p className="text-sm opacity-80 mt-6 max-w-md">
            A single pane of glass for students, teachers and HODs to stay on top of classes,
            medical leaves and department-wide intelligence.
          </p>
        </div>
        <div className="text-xs opacity-60">v1.0 · {new Date().getFullYear()}</div>

        {/* Decorative rings */}
        <div className="pointer-events-none absolute -bottom-40 -right-40 w-[500px] h-[500px] rounded-full border border-accent/30 spin-slow" />
        <div className="pointer-events-none absolute -top-32 -right-24 w-[300px] h-[300px] rounded-full border border-accent/20 spin-slow" />
      </div>

      {/* Right form */}
      <div className="flex items-center justify-center p-8">
        <div className="w-full max-w-md">
          <div className="md:hidden flex items-center gap-3 mb-8">
            <div className="w-10 h-10 rounded-lg bg-accent text-accent-foreground grid place-items-center font-display font-bold">A</div>
            <div className="font-display font-bold">Attenzo</div>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="font-display text-3xl">Sign in</CardTitle>
              <p className="text-sm text-muted-foreground">Use your college user ID and password.</p>
            </CardHeader>
            <CardContent>
              <form onSubmit={submit} className="space-y-4">
                <div>
                  <Label htmlFor="userId">User ID</Label>
                  <Input
                    id="userId"
                    value={userId}
                    onChange={(e) => setUserId(e.target.value)}
                    placeholder="e.g. 22bcs001 or teacher.anil"
                    data-testid="login-userid"
                    autoFocus
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="password">Password</Label>
                  <Input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    data-testid="login-password"
                    required
                  />
                </div>
                <Button type="submit" className="w-full" disabled={loading} data-testid="login-submit">
                  {loading ? "Signing in…" : "Sign in"}
                  <ArrowRight className="w-4 h-4 ml-2" />
                </Button>
                <div className="text-center">
                  <Link to="/forgot" className="text-sm text-accent hover:underline" data-testid="login-forgot-link">
                    Forgot your password?
                  </Link>
                </div>
              </form>
            </CardContent>
          </Card>

          {/* Quick demo fill */}
          <div className="mt-6 p-4 rounded-lg border border-dashed border-border bg-card/40">
            <div className="text-xs uppercase tracking-widest text-muted-foreground mb-2 flex items-center gap-2">
              <GraduationCap className="w-3 h-3" /> Demo accounts
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              {[
                ["admin", "Admin@123", "Admin"],
                ["hod.cse", "Hod@123", "HOD"],
                ["teacher.anil", "Teacher@123", "Teacher"],
                ["22bcs001", "Student@123", "Student"],
              ].map(([u, p, r]) => (
                <button
                  key={u}
                  onClick={() => quickFill(u, p)}
                  data-testid={`quick-fill-${r.toLowerCase()}`}
                  className="p-2 rounded border border-border hover:bg-secondary text-left transition-colors"
                >
                  <div className="font-semibold">{r}</div>
                  <div className="text-muted-foreground num">{u}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
