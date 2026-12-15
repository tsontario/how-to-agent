FROM buildpack-deps:bookworm-scm
RUN git config --system user.name "Stand-in" && git config --system user.email "stand-in@design.invalid" \
 && git config --system init.defaultBranch main
COPY . /design/
CMD ["sleep", "infinity"]
