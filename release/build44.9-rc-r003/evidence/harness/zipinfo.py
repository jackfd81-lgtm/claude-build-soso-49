import zipfile, sys, collections
z = zipfile.ZipFile(sys.argv[1]); il = z.infolist()
names = [i.filename for i in il]
print("entries", len(il), "sorted_order:", names == sorted(names))
dist = [n for n in names if ".dist-info/" in n]; print("dist-info tail:", names[-len(dist):] == dist, dist)
print("date_time set:", collections.Counter(i.date_time for i in il).most_common(3))
print("compress:", collections.Counter(i.compress_type for i in il), "create_system:", collections.Counter(i.create_system for i in il))
print("modes:", collections.Counter(oct(i.external_attr >> 16) for i in il))
for i in il:
    if (i.external_attr >> 16) & 0o111: print("  exec:", i.filename, oct(i.external_attr>>16))
print("first 8:", names[:8])
