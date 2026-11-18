import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { RequireAdmin, RequireAuth, useAuth } from "@/auth.jsx";
import TopBar from "@/components/TopBar.jsx";
import BottomNav from "@/components/BottomNav.jsx";
import PlayerBar from "@/components/PlayerBar.jsx";
import { usePlayer } from "@/player.jsx";
import LoginPage from "@/pages/LoginPage.jsx";
import HomePage from "@/pages/HomePage.jsx";
import SearchPage from "@/pages/SearchPage.jsx";
import ItemPage from "@/pages/ItemPage.jsx";
import ProfilePage from "@/pages/ProfilePage.jsx";
import EditProfilePage from "@/pages/EditProfilePage.jsx";
import FriendsPage from "@/pages/FriendsPage.jsx";
import GenrePage from "@/pages/GenrePage.jsx";
import PrivacyPage from "@/pages/PrivacyPage.jsx";
import MonitorPage from "@/pages/MonitorPage.jsx";
import ModerationPage from "@/pages/ModerationPage.jsx";

function MyProfile() {
  const { user, loading } = useAuth();
  if (loading) return null;
  return <Navigate to={user ? `/u/${user.username}` : "/login"} replace />;
}

export default function App() {
  const { pathname } = useLocation();
  const bare = pathname === "/login";
  const { current } = usePlayer();

  return (
    <div className="flex min-h-screen flex-col">
      {!bare && <TopBar />}
      <main
        className={
          bare
            ? "flex-1 p-4"
            : `mx-auto w-full max-w-6xl flex-1 px-4 pt-4 sm:px-6 md:pt-6 ${current ? "pb-44 md:pb-28" : "pb-24 md:pb-12"}`
        }
      >
        <div key={pathname} className="page-in">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/item/:itemId" element={<ItemPage />} />
          <Route path="/genre/:slug" element={<GenrePage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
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
          <Route
            path="/friends"
            element={
              <RequireAuth>
                <FriendsPage />
              </RequireAuth>
            }
          />
          <Route
            path="/monitor"
            element={
              <RequireAdmin>
                <MonitorPage />
              </RequireAdmin>
            }
          />
          <Route
            path="/moderation"
            element={
              <RequireAdmin>
                <ModerationPage />
              </RequireAdmin>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </div>
      </main>
      {!bare && <PlayerBar />}
      {!bare && <BottomNav />}
    </div>
  );
}
