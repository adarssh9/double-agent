export const SEAT_COLORS = ["#22d3ee", "#e879f9", "#fcd34d", "#34d399", "#60a5fa", "#fb923c"];

export function seatColor(names: string[], name: string | null | undefined): string {
  if (!name) return "#7c8794";
  const index = names.indexOf(name);
  return SEAT_COLORS[(index < 0 ? 0 : index) % SEAT_COLORS.length];
}

export function shortModel(model: string): string {
  return model.split("/").pop() ?? model;
}

export function cx(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

/** Seat positions around an ellipse, in percent of the table box (6 seats). */
export function seatPosition(index: number, count: number): { x: number; y: number } {
  const angle = ((-120 + (360 / count) * index) * Math.PI) / 180;
  return { x: 50 + 40 * Math.cos(angle), y: 50 + 38 * Math.sin(angle) };
}
