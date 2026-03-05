export function SkeletonCard() {
  return (
    <div className="bg-white rounded border border-gray-200 p-2.5 mb-2 animate-pulse">
      <div className="flex items-center gap-2">
        <span className="text-gray-300 text-[14px]">\u25B8</span>
        <div className="flex-1">
          <div className="flex items-center gap-1.5">
            <div className="h-3 bg-gray-200 rounded w-[60%]" />
            <div className="h-2 w-2 bg-gray-200 rounded-full" />
          </div>
          <div className="h-2.5 bg-gray-200 rounded w-[80%] mt-1.5" />
          <div className="h-2 bg-gray-200 rounded w-[50%] mt-1" />
        </div>
      </div>
    </div>
  );
}
