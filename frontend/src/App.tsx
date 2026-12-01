import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { useSession } from "./session";
import Accounts, { AccountDetail } from "./pages/Accounts";
import Login, { SetPassword } from "./pages/Login";
import Overview from "./pages/Overview";

// Only live TA'AL data is shown. License/billing/seat/alert/audit screens (pages/*.tsx) are kept in the code but not
// routed: TA'AL's API has no data for them yet.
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
          <Route index element={<Overview />} />
          <Route path="accounts" element={<Accounts />} />
          <Route path="accounts/:id" element={<AccountDetail />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      )}
    </Routes>
  );
}
