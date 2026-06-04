"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";

export const IntroSequence = ({ children }: { children: React.ReactNode }) => {
  const [showIntro, setShowIntro] = useState(true);
  const [isMounted, setIsMounted] = useState(false);

  useEffect(() => {
    setIsMounted(true);
    // Check if we've already shown the intro in this session
    const hasSeenIntro = sessionStorage.getItem("beyora_intro_seen");
    if (hasSeenIntro) {
      setShowIntro(false);
    } else {
      // Auto-hide intro after 5.5 seconds (duration of full cinematic sequence)
      const timer = setTimeout(() => {
        completeIntro();
      }, 5500);
      return () => clearTimeout(timer);
    }
  }, []);

  const completeIntro = () => {
    sessionStorage.setItem("beyora_intro_seen", "true");
    setShowIntro(false);
  };

  if (!isMounted) return null; // Avoid hydration mismatch

  return (
    <>
      <AnimatePresence>
        {showIntro && (
          <motion.div
            className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-black overflow-hidden"
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.8, ease: "easeInOut" }}
          >
            {/* Skip Button */}
            <button 
              onClick={completeIntro}
              className="absolute top-6 right-6 text-neutral-600 hover:text-neutral-300 text-xs font-mono tracking-widest uppercase transition-colors z-50"
            >
              Skip
            </button>

            {/* Subtle Grid Background (fades in during zoom out) */}
            <motion.div 
              className="absolute inset-0 bg-[linear-gradient(to_right,#4f4f4f2e_1px,transparent_1px),linear-gradient(to_bottom,#4f4f4f2e_1px,transparent_1px)] bg-[size:14px_24px] [mask-image:radial-gradient(ellipse_60%_50%_at_50%_0%,#000_70%,transparent_100%)]"
              initial={{ opacity: 0, scale: 1.1 }}
              animate={{ opacity: 0.3, scale: 1 }}
              transition={{ delay: 2, duration: 3, ease: "easeOut" }}
            />

            {/* Ambient Particles */}
            <div className="absolute inset-0 opacity-20">
               <div className="absolute top-1/4 left-1/4 w-32 h-32 bg-emerald-500/10 rounded-full blur-3xl animate-pulse" />
               <div className="absolute bottom-1/4 right-1/4 w-40 h-40 bg-neutral-500/10 rounded-full blur-3xl animate-pulse" style={{ animationDelay: "1s"}} />
            </div>

            {/* BEYORA Main Text - Starts centered, zooms out */}
            <motion.div
              layoutId="beyora-logo"
              className="relative z-10 flex flex-col items-center"
              initial={{ scale: 0.9, opacity: 0, filter: "blur(10px)" }}
              animate={{ scale: 1, opacity: 1, filter: "blur(0px)" }}
              transition={{ duration: 1.5, ease: [0.22, 1, 0.36, 1] }}
            >
              <h1 className="text-6xl md:text-8xl font-medium tracking-[0.2em] text-white">
                BEYORA
              </h1>
            </motion.div>

            {/* Subtitle */}
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 1.5, duration: 1 }}
              className="mt-6 z-10"
            >
              <p className="text-neutral-400 uppercase tracking-[0.3em] text-sm md:text-base font-medium">
                Market Intelligence Operating System
              </p>
            </motion.div>

            {/* Intelligence Nodes */}
            <motion.div 
              className="absolute bottom-20 flex space-x-6 z-10"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 3, duration: 1 }}
            >
              {['Liquidity', 'Structure', 'Orderflow', 'AI', 'Probability', 'Risk'].map((node, i) => (
                <motion.div
                  key={node}
                  initial={{ opacity: 0.2 }}
                  animate={{ opacity: [0.2, 1, 0.2] }}
                  transition={{ 
                    delay: 3 + (i * 0.2), 
                    duration: 1.5, 
                    repeat: 0,
                    ease: "easeInOut"
                  }}
                  className="flex flex-col items-center"
                >
                  <div className="w-1.5 h-1.5 rounded-full bg-neutral-300 mb-2 shadow-[0_0_10px_rgba(255,255,255,0.5)]" />
                  <span className="text-[10px] uppercase tracking-widest text-neutral-500 font-mono">{node}</span>
                </motion.div>
              ))}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main App Content - Fades in as Intro fades out */}
      <motion.div
        initial={hasSeenIntroBeforeMount() ? { opacity: 1 } : { opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: hasSeenIntroBeforeMount() ? 0 : 5, duration: 1 }}
        className="min-h-screen"
      >
        {children}
      </motion.div>
    </>
  );
};

// Helper to prevent flash on reload
const hasSeenIntroBeforeMount = () => {
  if (typeof window === "undefined") return false;
  return !!sessionStorage.getItem("beyora_intro_seen");
};
