/** The colour changes with time since a published line was reached, never its location. */
export function contourStyle(hour: number, t: number, isIndex: boolean) {
  const age = t - hour, active = age >= 0 && age < 1;
  const light = active ? 1 - age : 0;
  const colour = `rgb(${92 + Math.round(112 * light)}, ${183 + Math.round(62 * light)}, 255)`;
  return {
    colour, opacity: age < 0 ? 0 : 1, late: hour > 24,
    width: active ? 2 + 1.25 * light : isIndex ? 1.8 : 1.1,
  };
}
