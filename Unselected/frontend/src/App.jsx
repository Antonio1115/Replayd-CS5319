import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { RequireAuth, useAuth } from "@/auth.jsx";
import TopBar from "@/components/TopBar.jsx";
import BottomNav from "@/components/BottomNav.jsx";
import LoginPage from "@/pages/LoginPage.jsx";
import HomePage from "@/pages/HomePage.jsx";
import SearchPage from "@/pages/SearchPage.jsx";
import ItemPage from "@/pages/ItemPage.jsx";
import ProfilePage from "@/pages/ProfilePage.jsx";
import EditProfilePage from "@/pages/EditProfilePage.jsx";
import EventsPage from "@/pages/EventsPage.jsx";

function MyProfile() {
  const { user, loading } = useAuth();
  if (loading) return null;
  return <Navigate to={user ? `/u/${user.username}` : "/login"} replace />;
}

export default function App() {
  const { pathname } = useLocation();
  const bare = pathname === "/login";

  return (
    <div className="mx-auto flex min-h-screen max-w-2xl flex-col">
      {!bare && <TopBar />}
      <main className={bare ? "flex-1 p-4" : "flex-1 px-4 pt-4 pb-24"}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/item/:itemId" element={<ItemPage />} />
          <Route path="/u/:username" element={<ProfilePage />} />
          <Route path="/profile" element={<MyProfile />} />
          <Route
            path="/settings"
            element={
              <RequireAuth>
                <EditProfilePage />
              </RequireAuth>
            }
          />
          <Route path="/events" element={<EventsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      {!bare && <BottomNav />}
    </div>
  );
}
