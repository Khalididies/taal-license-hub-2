import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { useSession } from "./session";
import Accounts, { AccountDetail } from "./pages/Accounts";
import Alerts from "./pages/Alerts";
import Audit from "./pages/Audit";
import Billing from "./pages/Billing";
import Dashboard from "./pages/Dashboard";
import Login, { SetPassword } from "./pages/Login";
import Purchase from "./pages/Purchase";
import Renewal from "./pages/Renewal";
import Seats from "./pages/Seats";
import Users from "./pages/Users";
import Utilization from "./pages/Utilization";

export default function App() {
  const { user, ready } = useSession();
  return (
    <Routes>
      <Route path="/set-password" element={<SetPassword />} />
      {!ready ? (
        <Route path="*" element={<div className="login"><Loading /></div>} />
      ) : !user ? (
        <Route path="*" element={<Login />} />
      ) : (
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="accounts" element={<Accounts />} />
          <Route path="accounts/:id" element={<AccountDetail />} />
          <Route path="purchase" element={<Purchase />} />
          <Route path="seats" element={<Seats />} />
          <Route path="utilization" element={<Utilization />} />
          <Route path="billing" element={<Billing />} />
          <Route path="renewal" element={<Renewal />} />
          <Route path="audit" element={<Audit />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="users" element={<Users />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      )}
    </Routes>
  );
}
