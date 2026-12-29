/** Small helpers to build DOM in code and to touch it only when something changed. */

export function add<K extends keyof HTMLElementTagNameMap>(
  parent: HTMLElement,
  tag: K,
  className = '',
  text = '',
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  parent.append(element);
  return element;
}

/** Wraps a DOM write so that it runs only when the value differs from the last one. */
export function onChange<T extends string | number | boolean | null>(
  write: (value: T) => void,
): (value: T) => void {
  let last: T | undefined;
  return (value) => {
    if (value === last) return;
    last = value;
    write(value);
  };
}

/** A setter for an element's text. */
export const textOf = (element: HTMLElement) =>
  onChange<string>((text) => {
    element.textContent = text;
  });

/** A setter that adds or removes a class. */
export const classOf = (element: HTMLElement, name: string) =>
  onChange<boolean>((on) => {
    element.classList.toggle(name, on);
  });
