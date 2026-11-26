"use client";

import { useEffect, useState } from "react";

interface AnimatedVisibilityProps {
  show: boolean;
  children: React.ReactNode;
}

export default function AnimatedVisibility({
  show,
  children,
}: AnimatedVisibilityProps) {
  const [mounted, setMounted] = useState(show);
  const [animation, setAnimation] = useState("");
  const [exiting, setExiting] = useState(false);

  useEffect(() => {
    if (show) {
      setMounted(true);
      setExiting(false);
      setAnimation("animate-fade-in");
    } else if (mounted) {
      setExiting(true);
      setAnimation("animate-fade-out");

      const timer = setTimeout(() => {
        setMounted(false);
        setExiting(false);
      }, 600);

      return () => clearTimeout(timer);
    }
  }, [show, mounted]);

  if (!mounted) return null;

  return (
    <div
      className={`${animation} ${
        exiting ? "absolute inset-0 pointer-events-none" : "relative"
      }`}
    >
      {children}
    </div>
  );
}