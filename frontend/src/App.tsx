import { useEffect, useMemo, useState } from "react";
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
  useEffect(() => {
    const onHashChange = () => setRoute(readRoute());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  const navigate = (hash: string) => {
    window.location.hash = hash;
    setRoute(readRoute());
  };
  const content = useMemo(() => {
    if (route.page === "course" && route.courseId)
      return (
        <CourseWorkspace
          courseId={route.courseId}
          onBack={() => navigate("#courses")}
        />
      );
    if (route.page === "courses")
      return <CoursesPage onOpenCourse={(id) => navigate(`#course/${id}`)} />;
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
