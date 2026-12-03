import { Compass } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Button, Card, EmptyState } from "../components/ui";

export default function NotFound() {
  const navigate = useNavigate();
  return (
    <Card>
      <EmptyState
        icon={Compass}
        title="Page not found"
        description="The page you are looking for does not exist."
        action={<Button onClick={() => navigate("/")}>Back to dashboard</Button>}
      />
    </Card>
  );
}
