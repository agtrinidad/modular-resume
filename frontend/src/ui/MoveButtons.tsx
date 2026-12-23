import { useRef } from "react";

/** Buttons for reordering without dragging. Focus follows the row, and steps to the other button at an end. */
export function MoveButtons({ index, count, onMove }: { index: number; count: number; onMove: (to: number) => void }) {
  const up = useRef<HTMLButtonElement>(null);
  const down = useRef<HTMLButtonElement>(null);
  const move = (to: number) => {
    onMove(to);
    const wanted = to < index ? up : down;
    const other = to < index ? down : up;
    // React moves the row in the page after this handler, which drops focus.
    requestAnimationFrame(() => {
      const button = wanted.current?.disabled ? other.current : wanted.current;
      button?.focus();
    });
  };
  return (
    <>
      <button ref={up} type="button" className="btn" disabled={index === 0} onClick={() => move(index - 1)}>
        Move up
      </button>
      <button ref={down} type="button" className="btn" disabled={index === count - 1} onClick={() => move(index + 1)}>
        Move down
      </button>
    </>
  );
}
