// Shared dashboard shell: sidebar + topbar + page slot
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../../store/auth";
import { useTheme } from "../../store/theme";
import { Button } from "../../components/ui/button";
import { LayoutDashboard, Users, BookOpen, CalendarDays, Megaphone, Stethoscope,
  Upload, LogOut, Moon, Sun, Settings, GraduationCap, ClipboardCheck, CalendarX, Bell,
  History, Move } from "lucide-react";
import NotificationsBell from "./NotificationsBell";

const NAVS = {
  admin: [
    { to: "/admin", label: "Overview", icon: LayoutDashboard, end: true },
    { to: "/admin/users", label: "Users", icon: Users },
    { to: "/admin/upload", label: "Excel Upload", icon: Upload },
    { to: "/admin/subjects", label: "Subjects", icon: BookOpen },
    { to: "/admin/editor", label: "TT Editor", icon: Move },
    { to: "/announcements", label: "Announcements", icon: Megaphone },
    { to: "/holidays", label: "Holidays", icon: CalendarX },
    { to: "/timetable", label: "Timetable", icon: CalendarDays },
    { to: "/audit", label: "Audit Log", icon: History },
  ],
  hod: [
    { to: "/hod", label: "Department", icon: LayoutDashboard, end: true },
    { to: "/admin/users", label: "People", icon: Users },
    { to: "/admin/subjects", label: "Subjects", icon: BookOpen },
    { to: "/admin/editor", label: "TT Editor", icon: Move },
    { to: "/announcements", label: "Announcements", icon: Megaphone },
    { to: "/holidays", label: "Holidays", icon: CalendarX },
    { to: "/timetable", label: "Timetable", icon: CalendarDays },
    { to: "/medical", label: "Medical Reviews", icon: Stethoscope },
    { to: "/audit", label: "Audit Log", icon: History },
  ],
  teacher: [
    { to: "/teacher", label: "Today", icon: LayoutDashboard, end: true },
    { to: "/teacher/subjects", label: "My Subjects", icon: BookOpen },
    { to: "/timetable", label: "My Timetable", icon: CalendarDays },
    { to: "/teacher/mark", label: "Mark Attendance", icon: ClipboardCheck },
    { to: "/medical", label: "Medical", icon: Stethoscope },
  ],
  student: [
    { to: "/student", label: "My Attendance", icon: LayoutDashboard, end: true },
    { to: "/timetable", label: "Timetable", icon: CalendarDays },
    { to: "/student/medical", label: "Medical Leave", icon: Stethoscope },
    { to: "/announcements", label: "Announcements", icon: Megaphone },
  ],
};

export default function Layout() {
  const { user, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const nav = useNavigate();
  const items = (user && NAVS[user.role]) || [];

  const handleLogout = async () => {
    await logout();
    nav("/login");
  };

  return (
    <div className="min-h-screen flex bg-background">
      {/* Sidebar */}
      <aside className="hidden md:flex flex-col w-64 border-r border-border bg-card/40 backdrop-blur">
        <Link to="/" className="px-6 py-6 flex items-center gap-2 border-b border-border">
          <div className="w-9 h-9 rounded-lg bg-accent text-accent-foreground grid place-items-center font-display font-bold">
            A
          </div>
          <div>
            <div className="font-display font-bold tracking-tight text-lg leading-none">Attenzo</div>
            <div className="text-xs text-muted-foreground mt-1">Attendance OS</div>
          </div>
        </Link>

        <nav className="flex-1 p-3 space-y-1">
          {items.map((it) => (
            <NavLink
              key={it.to}
              to={it.to}
              end={it.end}
              data-testid={`nav-${it.label.toLowerCase().replace(/\s+/g, "-")}`}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors ${
                  isActive
                    ? "bg-accent text-accent-foreground font-semibold"
                    : "text-muted-foreground hover:bg-secondary hover:text-foreground"
                }`
              }
            >
              <it.icon className="w-4 h-4" />
              {it.label}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-border space-y-1">
          <NavLink
            to="/settings"
            data-testid="nav-settings"
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors ${
                isActive ? "bg-secondary text-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground"
              }`
            }
          >
            <Settings className="w-4 h-4" /> Settings
          </NavLink>
          <button
            onClick={handleLogout}
            data-testid="btn-logout"
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-muted-foreground hover:bg-secondary hover:text-foreground"
          >
            <LogOut className="w-4 h-4" /> Logout
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 flex flex-col">
        <header className="h-16 border-b border-border flex items-center justify-between px-6 bg-card/30 backdrop-blur sticky top-0 z-20">
          <div>
            <div className="text-[11px] uppercase tracking-widest text-muted-foreground">Signed in as</div>
            <div className="text-sm font-semibold flex items-center gap-2" data-testid="user-greeting">
              <GraduationCap className="w-4 h-4 text-accent" />
              {user?.name}{" "}
              <span className="text-muted-foreground font-normal">· {user?.role} · {user?.department}</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <NotificationsBell />
            <Button variant="ghost" size="icon" onClick={toggle} aria-label="Toggle theme" data-testid="theme-toggle">
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </Button>
          </div>
        </header>
        <div className="flex-1 p-6 md:p-8 max-w-[1400px] w-full mx-auto fade-up">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
