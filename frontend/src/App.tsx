import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Layout } from "./components/Layout";
import { CourseWorkspace } from "./features/CourseWorkspace";
import { CoursesPage } from "./features/CoursesPage";
import { OverviewPage } from "./features/OverviewPage";

type Route = { page: "overview" | "courses" | "course"; courseId?: string };

function readRoute(): Route {
  const hash = window.location.hash.replace(/^#/, "");
  if (hash.startsWith("course/"))
    return { page: "course", courseId: hash.slice("course/".length) };
  if (hash === "courses") return { page: "courses" };
  return { page: "overview" };
}

export function App() {
  const [route, setRoute] = useState<Route>(readRoute);
  const ingestionDirty = useRef(false);
  const restoreHashChange = useRef(false);
  const navigate = useCallback((hash: string) => {
    if (
      ingestionDirty.current &&
      !window.confirm(
        "You have unsaved ingestion review changes. Leave this page and discard them?",
      )
    ) {
      return;
    }
    ingestionDirty.current = false;
    window.location.hash = hash;
    setRoute(readRoute());
  }, []);
  useEffect(() => {
    const onHashChange = () => {
      if (restoreHashChange.current) {
        restoreHashChange.current = false;
        return;
      }
      if (
        ingestionDirty.current &&
        !window.confirm(
          "You have unsaved ingestion review changes. Leave this page and discard them?",
        )
      ) {
        restoreHashChange.current = true;
        window.location.hash =
          route.page === "course"
            ? `#course/${route.courseId}`
            : `#${route.page}`;
        return;
      }
      ingestionDirty.current = false;
      setRoute(readRoute());
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [route]);
  const content = useMemo(() => {
    if (route.page === "course" && route.courseId)
      return (
        <CourseWorkspace
          courseId={route.courseId}
          onBack={() => navigate("#courses")}
        />
      );
    if (route.page === "courses")
      return (
        <CoursesPage
          onOpenCourse={(id) => navigate(`#course/${id}`)}
          onIngestionDirtyChange={(dirty) => {
            ingestionDirty.current = dirty;
          }}
        />
      );
    return (
      <OverviewPage
        onOpenCourses={() => navigate("#courses")}
        onOpenCourse={(id) => navigate(`#course/${id}`)}
      />
    );
  }, [route]);
  return (
    <Layout page={route.page} onNavigate={navigate}>
      {content}
    </Layout>
  );
}
