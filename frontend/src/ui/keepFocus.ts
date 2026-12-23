import { useEffect, type RefObject } from "react";

const CONTROLS = "a[href], button, input:not([hidden]), select, textarea, summary";
/** Long enough for a screen to finish its own focus move first. */
const SETTLE_MS = 150;

const usable = (e: HTMLElement) => !e.matches(":disabled") && e.getClientRects().length > 0;

/**
 * When the focused control disappears or is disabled, the browser drops focus to the top of the page.
 * This puts it on the control that took its place, so keyboard and screen reader users keep theirs.
 */
export function useKeepFocus(box: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const root = box.current;
    if (!root) return;
    let last: { element: HTMLElement; index: number } | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    // A dialog inside this box looks after its own controls.
    const mine = (e: Element) => e.closest("dialog") === root.closest("dialog");
    const controls = () => [...root.querySelectorAll<HTMLElement>(CONTROLS)].filter(mine);
    const onFocus = (event: FocusEvent) => {
      const element = event.target as HTMLElement;
      if (!mine(element)) return;
      const index = controls().indexOf(element);
      last = index < 0 ? null : { element, index };
    };
    // A click on empty space gives focus up on purpose.
    const onPointer = () => {
      last = null;
    };
    const restore = () => {
      if (!last || (document.activeElement && document.activeElement !== document.body)) return;
      const all = controls();
      const at = last.element.isConnected ? all.indexOf(last.element) : last.index;
      const next = all.slice(Math.max(at, 0)).find(usable) ?? all.slice(0, Math.max(at, 0)).reverse().find(usable);
      next?.focus({ preventScroll: true });
      next?.scrollIntoView({ block: "nearest" });
    };
    const observer = new MutationObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(restore, SETTLE_MS);
    });
    root.addEventListener("focusin", onFocus);
    root.addEventListener("pointerdown", onPointer);
    observer.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"] });
    return () => {
      clearTimeout(timer);
      observer.disconnect();
      root.removeEventListener("focusin", onFocus);
      root.removeEventListener("pointerdown", onPointer);
    };
  }, [box]);
}
