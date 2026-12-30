import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { Toaster } from "sonner";
import "./index.css";
import { JobDock, TopBar } from "./Shell";
import { PromptLab } from "./promptlab/PromptLab";
import { Create } from "./pages/Create";
import { Director } from "./pages/Director";
import { Session } from "./pages/Session";
import { Home } from "./pages/Home";
import { Project } from "./pages/Project";
import { References } from "./pages/References";
import { Renders } from "./pages/Renders";
import { SystemPage } from "./pages/SystemPage";
import { resumeJobs, useStore } from "./store";

function App() {
  const route = useStore((s) => s.route);
  useEffect(() => { resumeJobs().catch(() => {}); }, []);
  const key = route.page === "project" ? `project-${route.id}` : route.page === "session" ? `s-${route.id}` : route.page;

  return (
    <div className="grain flex h-full flex-col">
      <TopBar />
      <main className="relative min-w-0 flex-1 overflow-hidden">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={key}
            className="h-full"
            initial={{ opacity: 0, filter: "blur(4px)" }}
            animate={{ opacity: 1, filter: "blur(0px)" }}
            exit={{ opacity: 0, filter: "blur(4px)", transition: { duration: 0.12 } }}
            transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
          >
            {route.page === "create" && <Create />}
            {route.page === "director" && <Director />}
            {route.page === "session" && <Session id={route.id} />}
            {route.page === "home" && <Home />}
            {route.page === "project" && <Project id={route.id} />}
            {route.page === "renders" && <Renders />}
            {route.page === "refs" && <References />}
            {route.page === "system" && <SystemPage />}
          </motion.div>
        </AnimatePresence>
      </main>
      <PromptLab />
      <JobDock />
      <Toaster theme="dark" position="top-center" toastOptions={{ className: "!bg-panel !border-line !text-fg !rounded-2xl !font-sans" }} />
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <App />
    </MotionConfig>
  </StrictMode>,
);
