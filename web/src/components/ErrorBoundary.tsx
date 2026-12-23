import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  resetKey: string;
  children: ReactNode;
}
interface State {
  error: Error | null;
}

export class ViewErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidUpdate(prevProps: Props) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("[ViewErrorBoundary]", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{ padding: 18, borderRadius: 10, background: "#1b1215", border: "1px solid #f87171", color: "#fecaca", fontFamily: "var(--font-mono)", fontSize: 12.5 }}>
          <strong style={{ color: "#f87171", display: "block", marginBottom: 6 }}>Render error in this view:</strong>
          <div>{this.state.error.message}</div>
          <pre style={{ marginTop: 10, fontSize: 11, color: "#fca5a5", whiteSpace: "pre-wrap" }}>{this.state.error.stack?.slice(0, 600)}</pre>
        </div>
      );
    }
    return this.props.children;
  }
}
