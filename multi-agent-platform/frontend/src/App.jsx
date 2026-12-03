import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import ExecutionView from "./pages/ExecutionView";
import History from "./pages/History";
import NewRequest from "./pages/NewRequest";
import NotFound from "./pages/NotFound";
import ReportView from "./pages/ReportView";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="new" element={<NewRequest />} />
        <Route path="executions" element={<History />} />
        <Route path="executions/:id" element={<ExecutionView />} />
        <Route path="executions/:id/report" element={<ReportView />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
