// Landing / entry router: sends the user to the role-specific dashboard or /login.
import { Navigate } from "react-router-dom";
import { useAuth } from "../store/auth";

export default function RoleRedirect() {
  const { user } = useAuth();
  if (user === null) return null;
  if (user === false) return <Navigate to="/login" replace />;
  if (user.first_login) return <Navigate to="/first-login" replace />;
  const r = user.role;
  if (r === "admin") return <Navigate to="/admin" replace />;
  if (r === "hod") return <Navigate to="/hod" replace />;
  if (r === "teacher") return <Navigate to="/teacher" replace />;
  return <Navigate to="/student" replace />;
}
