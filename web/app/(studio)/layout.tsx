import { AppSidebar } from "@/app/(studio)/app-sidebar";
import { SidebarProvider } from "@/components/ui/sidebar";

export default function StudioLayout({ children }: LayoutProps<"/">) {
  return (
    <SidebarProvider className="flex-col md:flex-row">
      <AppSidebar />
      <main className="flex min-w-0 flex-1 flex-col gap-5 px-4 py-6 sm:px-6 md:px-10 md:py-7">
        {children}
      </main>
    </SidebarProvider>
  );
}
