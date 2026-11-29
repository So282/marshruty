import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { error: Error | null };

/** Keeps a rendering bug in one screen from blanking the whole application. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unhandled UI error", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="error-screen">
        <span className="section-kicker">Что-то пошло не так</span>
        <h1>Экран не загрузился</h1>
        <p>
          Мы уже знаем об ошибке. Попробуйте обновить страницу — маршруты и отзывы сохранены на
          сервере.
        </p>
        <button className="primary-button" onClick={() => window.location.reload()} type="button">
          Обновить страницу
        </button>
      </div>
    );
  }
}
