// Forgot password flow: start -> verify answer -> reset password.
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, formatApiError } from "../../api";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "sonner";
import { KeyRound } from "lucide-react";

export default function ForgotPassword() {
  const [step, setStep] = useState(1);
  const [userId, setUserId] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [meta, setMeta] = useState(null);
  const [loading, setLoading] = useState(false);
  const nav = useNavigate();

  const start = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const { data } = await api.post("/auth/forgot/start", { userId });
      setQuestion(data.security_question);
      setMeta(data);
      setStep(2);
    } catch (e) {
      toast.error(formatApiError(e));
    } finally { setLoading(false); }
  };

  const reset = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post("/auth/forgot/reset", { userId, answer: answer.trim().toLowerCase(), new_password: newPassword });
      toast.success("Password reset. Please login.");
      nav("/login");
    } catch (e) {
      toast.error(formatApiError(e));
    } finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <div className="flex items-center gap-2 text-accent">
            <KeyRound className="w-5 h-5" />
            <div className="text-xs uppercase tracking-widest">Account recovery</div>
          </div>
          <CardTitle className="font-display text-3xl">Forgot password</CardTitle>
          <p className="text-sm text-muted-foreground">
            We'll verify your identity using the security answer you set up on first login.
            Too many wrong attempts will temporarily lock your account.
          </p>
        </CardHeader>
        <CardContent>
          {step === 1 && (
            <form onSubmit={start} className="space-y-4">
              <div>
                <Label>User ID</Label>
                <Input value={userId} onChange={(e) => setUserId(e.target.value)} required data-testid="forgot-userid" />
              </div>
              <Button type="submit" disabled={loading} className="w-full" data-testid="forgot-start-btn">
                {loading ? "Checking…" : "Find my account"}
              </Button>
            </form>
          )}

          {step === 2 && (
            <form onSubmit={reset} className="space-y-4">
              <div className="p-3 rounded-lg bg-muted text-sm">
                <div className="text-xs uppercase text-muted-foreground tracking-widest">Your security question</div>
                <div className="mt-1 font-semibold">{question}</div>
                {meta?.department && (
                  <div className="text-xs text-muted-foreground mt-1">
                    If you're locked out, contact the <strong>{meta.department}</strong> admin.
                  </div>
                )}
              </div>
              <div>
                <Label>Answer</Label>
                <Input value={answer} onChange={(e) => setAnswer(e.target.value)} required data-testid="forgot-answer" />
              </div>
              <div>
                <Label>New password</Label>
                <Input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} minLength={6} required data-testid="forgot-newpassword" />
              </div>
              <Button type="submit" disabled={loading} className="w-full" data-testid="forgot-reset-btn">
                {loading ? "Resetting…" : "Reset password"}
              </Button>
            </form>
          )}

          <div className="mt-6 text-center">
            <Link to="/login" className="text-sm text-muted-foreground hover:text-foreground">← Back to login</Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
