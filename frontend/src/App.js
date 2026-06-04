// Main app - routes, providers, toasts.
import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "sonner";
import { AuthProvider } from "./store/auth";
import { ThemeProvider } from "./store/theme";
import { RealtimeProvider } from "./store/realtime";

import Login from "./pages/auth/Login";
import FirstLoginSecurity from "./pages/auth/FirstLoginSecurity";
import ForgotPassword from "./pages/auth/ForgotPassword";

import Layout from "./components/layout/Layout";
import ProtectedRoute from "./components/layout/ProtectedRoute";
import RoleRedirect from "./pages/RoleRedirect";
import Settings from "./pages/Settings";

import StudentDashboard from "./pages/student/StudentDashboard";
import StudentMedical from "./pages/student/StudentMedical";

import TeacherDashboard from "./pages/teacher/TeacherDashboard";
import Subjects from "./pages/teacher/Subjects";
import MarkAttendance from "./pages/teacher/MarkAttendance";
import SubjectDetail from "./pages/teacher/SubjectDetail";

import AdminDashboard from "./pages/admin/AdminDashboard";
import UsersTable from "./pages/admin/UsersTable";
import ExcelUpload from "./pages/admin/ExcelUpload";
import ManageSubjects from "./pages/admin/ManageSubjects";
import TimetableEditor from "./pages/admin/TimetableEditor";
import AuditLog from "./pages/AuditLog";

import HODDashboard from "./pages/hod/HODDashboard";
import Announcements from "./pages/hod/Announcements";
import Holidays from "./pages/hod/Holidays";

import Timetable from "./pages/Timetable";
import MedicalReviews from "./pages/MedicalReviews";

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <RealtimeProvider>
          <div className="App">
            <BrowserRouter>
            <Routes>
              {/* Public */}
              <Route path="/login" element={<Login />} />
              <Route path="/forgot" element={<ForgotPassword />} />
              <Route path="/first-login" element={
                <ProtectedRoute><FirstLoginSecurity /></ProtectedRoute>
              } />

              {/* Protected shell */}
              <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
                <Route index element={<RoleRedirect />} />
                <Route path="settings" element={<Settings />} />

                {/* Student */}
                <Route path="student" element={<ProtectedRoute roles={["student"]}><StudentDashboard /></ProtectedRoute>} />
                <Route path="student/medical" element={<ProtectedRoute roles={["student"]}><StudentMedical /></ProtectedRoute>} />

                {/* Teacher */}
                <Route path="teacher" element={<ProtectedRoute roles={["teacher"]}><TeacherDashboard /></ProtectedRoute>} />
                <Route path="teacher/subjects" element={<ProtectedRoute roles={["teacher"]}><Subjects /></ProtectedRoute>} />
                <Route path="teacher/mark" element={<ProtectedRoute roles={["teacher", "admin", "hod"]}><MarkAttendance /></ProtectedRoute>} />
                <Route path="teacher/subject/:id" element={<ProtectedRoute roles={["teacher", "admin", "hod"]}><SubjectDetail /></ProtectedRoute>} />

                {/* Admin */}
                <Route path="admin" element={<ProtectedRoute roles={["admin"]}><AdminDashboard /></ProtectedRoute>} />
                <Route path="admin/users" element={<ProtectedRoute roles={["admin", "hod"]}><UsersTable /></ProtectedRoute>} />
                <Route path="admin/upload" element={<ProtectedRoute roles={["admin", "hod"]}><ExcelUpload /></ProtectedRoute>} />
                <Route path="admin/subjects" element={<ProtectedRoute roles={["admin", "hod"]}><ManageSubjects /></ProtectedRoute>} />
                <Route path="admin/editor" element={<ProtectedRoute roles={["admin", "hod"]}><TimetableEditor /></ProtectedRoute>} />
                <Route path="audit" element={<ProtectedRoute roles={["admin", "hod"]}><AuditLog /></ProtectedRoute>} />

                {/* HOD */}
                <Route path="hod" element={<ProtectedRoute roles={["hod"]}><HODDashboard /></ProtectedRoute>} />

                {/* Shared */}
                <Route path="announcements" element={<Announcements />} />
                <Route path="holidays" element={<Holidays />} />
                <Route path="timetable" element={<Timetable />} />
                <Route path="medical" element={<ProtectedRoute roles={["teacher", "hod", "admin"]}><MedicalReviews /></ProtectedRoute>} />
              </Route>
            </Routes>
          </BrowserRouter>
          <Toaster richColors position="top-right" theme="system" />
          </div>
        </RealtimeProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
