import { useState } from "react";
import { Icon } from "./Icons";

export function Stars({
  value,
  size = 16,
  className = "",
}: {
  value: number;
  size?: number;
  className?: string;
}) {
  const rounded = Math.round(value * 2) / 2;
  return (
    <span className={`stars ${className}`} aria-label={`Оценка ${value} из 5`}>
      {[1, 2, 3, 4, 5].map((star) => {
        const filled = rounded >= star;
        const half = !filled && rounded >= star - 0.5;
        return (
          <span
            className={`stars__item ${filled ? "is-filled" : ""} ${half ? "is-half" : ""}`}
            key={star}
          >
            <Icon name="star" size={size} />
          </span>
        );
      })}
    </span>
  );
}

export function StarsInput({
  value,
  onChange,
  disabled = false,
}: {
  value: number;
  onChange: (value: number) => void;
  disabled?: boolean;
}) {
  const [hover, setHover] = useState(0);
  const active = hover || value;
  return (
    <div className="stars-input" role="radiogroup" aria-label="Оценка маршрута">
      {[1, 2, 3, 4, 5].map((star) => (
        <button
          aria-checked={value === star}
          aria-label={`${star} из 5`}
          className={`stars-input__button ${active >= star ? "is-active" : ""}`}
          disabled={disabled}
          key={star}
          onClick={() => onChange(star)}
          onMouseEnter={() => setHover(star)}
          onMouseLeave={() => setHover(0)}
          role="radio"
          type="button"
        >
          <Icon name="star" size={26} />
        </button>
      ))}
      <span className="stars-input__label">
        {value ? `${value} из 5` : "Выберите оценку"}
      </span>
    </div>
  );
}
