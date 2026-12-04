.PHONY: test package
test:
	python3 -m unittest discover -s tests -v
package: test
	bash packaging/build.sh
