// ProtectedRoute: gates a route based on auth state and optional role list.
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../../store/auth";

export default function ProtectedRoute({ children, roles }) {
  const { user } = useAuth();
  const loc = useLocation();

  if (user === null) {
    // still checking session
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="num text-muted-foreground" data-testid="auth-checking">Loading…</div>
      </div>
    );
  }
  if (user === false) {
    return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  }
  // Force first-login security Q setup before anything else
  if (user.first_login && loc.pathname !== "/first-login") {
    return <Navigate to="/first-login" replace />;
  }
  if (roles && !roles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return children;
}
