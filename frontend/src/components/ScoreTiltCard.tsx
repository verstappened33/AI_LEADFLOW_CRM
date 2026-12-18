import { motion, useMotionValue, useSpring, useTransform } from "motion/react";
import { useRef, useState } from "react";
import type { LeadClassification } from "../types/api";

interface ScoreTiltCardProps {
  score: number;
  classification: LeadClassification;
  buyingReadiness: number;
  businessFit: number;
  scoringVersion: string;
}

export function ScoreTiltCard({
  score,
  classification,
  buyingReadiness,
  businessFit,
  scoringVersion,
}: ScoreTiltCardProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState(false);

  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const smoothX = useSpring(x, { stiffness: 280, damping: 28 });
  const smoothY = useSpring(y, { stiffness: 280, damping: 28 });

  const rotateX = useTransform(smoothY, [-0.5, 0.5], ["5deg", "-5deg"]);
  const rotateY = useTransform(smoothX, [-0.5, 0.5], ["-5deg", "5deg"]);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    x.set((e.clientX - rect.left) / rect.width - 0.5);
    y.set((e.clientY - rect.top) / rect.height - 0.5);
  };

  const handleMouseLeave = () => {
    setHovered(false);
    x.set(0);
    y.set(0);
  };

  const accentBorder =
    classification === "HOT"
      ? "border-rose-200/80 from-rose-50/70 via-white to-white"
      : classification === "WARM"
      ? "border-amber-200/80 from-amber-50/70 via-white to-white"
      : "border-sky-200/80 from-sky-50/70 via-white to-white";

  return (
    <div style={{ perspective: 1000 }}>
      <motion.div
        ref={ref}
        onMouseMove={handleMouseMove}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={handleMouseLeave}
        style={{ rotateX, rotateY, transformStyle: "preserve-3d" }}
        className={`relative overflow-hidden rounded-xl border bg-gradient-to-br p-4 shadow-sm transition-shadow duration-300 ${accentBorder} ${
          hovered ? "shadow-md" : ""
        }`}
      >
        <div
          className={`pointer-events-none absolute inset-0 bg-gradient-to-tr from-indigo-500/5 via-transparent to-white/40 transition-opacity duration-300 ${
            hovered ? "opacity-100" : "opacity-0"
          }`}
        />
        <div className="relative flex items-baseline justify-between" style={{ transform: "translateZ(20px)" }}>
          <div>
            <div className="text-xs font-medium text-slate-500">
              Overall Score ({scoringVersion})
            </div>
            <div className="tabular-nums mt-0.5 text-3xl font-bold tracking-tight text-slate-900">
              {score} <span className="text-base font-medium text-slate-400">/ 100</span>
            </div>
          </div>
          <div className="tabular-nums text-right text-xs text-slate-600">
            <div>
              Buying Readiness: <strong className="text-slate-900">{buyingReadiness}/80</strong>
            </div>
            <div className="mt-0.5">
              Business Fit: <strong className="text-slate-900">{businessFit}/20</strong>
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  );
}
