from issue_agent.tools import (search_repository, read_file, find_tests,)


print("SEARCH: refresh")
print(search_repository("refresh"))


print("\nSEARCH: jwt")
print(search_repository("jwt"))


print("\nTEST SEARCH: refresh")
print(find_tests("refresh"))


print("\nREAD FILE:")
print(read_file("src/auth/tokens.py"))