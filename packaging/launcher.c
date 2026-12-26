/* The Mac app needs a real program as its start file. This one starts the Python that is in the same app. */
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(void) {
  char raw[PATH_MAX], me[PATH_MAX], python[PATH_MAX], start[PATH_MAX];
  uint32_t n = sizeof raw;
  if (_NSGetExecutablePath(raw, &n) || !realpath(raw, me)) return 1;
  char *here = dirname(me);
  snprintf(python, sizeof python, "%s/../Resources/python/bin/python3", here);
  snprintf(start, sizeof start, "%s/../Resources/app/start.pyw", here);
  execl(python, python, "-s", "-B", start, (char *)0);
  perror("Unclash could not start");
  return 1;
}
